package com.lynq.iam.service;

import com.lynq.iam.aspect.AuditLog;
import com.lynq.iam.controller.response.AccessTokenRefreshedResponse;
import com.lynq.iam.controller.response.CheckEmailResponse;
import com.lynq.iam.controller.response.CheckUsernameResponse;
import com.lynq.iam.controller.response.UserInfoRestResponse;
import com.lynq.iam.controller.response.UserRestResponse;
import com.lynq.iam.exceptions.ForbiddenException;
import com.lynq.iam.exceptions.InvalidPasswordException;
import com.lynq.iam.exceptions.UserNotFoundException;
import com.lynq.iam.model.Role;
import com.lynq.iam.model.UserEntity;
import com.lynq.iam.repository.UserRepository;
import com.lynq.iam.security.RefreshTokenGenerator;
import lombok.extern.log4j.Log4j2;
import org.springframework.dao.DataAccessException;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import java.util.regex.Pattern;

@Service
@Log4j2
public class AuthService {

  private static final String INVALID_REFRESH_TOKEN_EXCEPTION = "Invalid refresh token";
  private static final String USER_NOT_FOUND_EXCEPTION = "User not found";

  private static final int USERNAME_MIN_LENGTH = 3;
  private static final int USERNAME_MAX_LENGTH = 20;
  private static final String USERNAME_BLANK_REASON = "Username must not be blank";
  private static final String USERNAME_LENGTH_REASON =
      "Username must be between " + USERNAME_MIN_LENGTH + " and " + USERNAME_MAX_LENGTH + " characters";
  private static final String USERNAME_TAKEN_REASON = "Username is already taken";

  private static final int EMAIL_MAX_LENGTH = 100;
  // Possessive quantifiers throughout: the greedy form recurses once per domain
  // label inside java.util.regex, so an address with enough dots overflows the
  // stack before the length check below can reject it. Each repetition here is
  // over a character class that excludes its own delimiter, so giving up a
  // repetition could never rescue a failing match — dropping the backtracking
  // is free and leaves the accepted language unchanged.
  private static final Pattern EMAIL_PATTERN =
      Pattern.compile("^[^@\\s]++@[^@\\s.]++(?:\\.[^@\\s.]++)++$");
  private static final String EMAIL_BLANK_REASON = "Email must not be blank";
  private static final String EMAIL_LENGTH_REASON =
      "Email must not exceed " + EMAIL_MAX_LENGTH + " characters";
  private static final String EMAIL_FORMAT_REASON = "Email format is invalid";
  private static final String EMAIL_TAKEN_REASON = "Email is already taken";

  private final UserService userService;
  private final UserRepository userRepository;
  private final PasswordEncoder passwordEncoder;
  private final JWTService jwtService;
  private final RefreshTokenGenerator refreshTokenGenerator;
  private final RedisService redisService;
  private final LoginAttemptService loginAttemptService;

  public AuthService(UserService userService, UserRepository userRepository,
                     PasswordEncoder passwordEncoder, JWTService jwtService,
                     RefreshTokenGenerator refreshTokenGenerator, RedisService redisService,
                     LoginAttemptService loginAttemptService) {
    this.userService = userService;
    this.userRepository = userRepository;
    this.passwordEncoder = passwordEncoder;
    this.jwtService = jwtService;
    this.refreshTokenGenerator = refreshTokenGenerator;
    this.redisService = redisService;
    this.loginAttemptService = loginAttemptService;
  }

  @AuditLog
  public UserRestResponse registerUser(String username, String password, String email, Role role) {
    UserEntity user = userService.createUser(username, password, email, role);

    String accessToken = jwtService.generateAccessToken(user);
    String refreshToken = refreshTokenGenerator.generate();
    redisService.saveRefreshTokenForUser(user.getId(), refreshToken);

    return UserRestResponse.builder()
        .id(user.getId())
        .username(user.getUsername())
        .email(user.getEmail())
        .accessToken(accessToken)
        .refreshToken(refreshToken)
        .build();
  }

  @AuditLog
  public UserRestResponse loginByUsername(String username, String password) {
    UserEntity user = userRepository.findByUsername(username)
        .orElseThrow(() -> {
          log.error("message= Username not found, username={}", username);
          return new UserNotFoundException("Invalid username or password");
        });

    loginAttemptService.registerAttempt(user.getId());
    if (!passwordEncoder.matches(password, user.getPassword())) {
      log.error("message= Invalid password for username, username={}", username);
      throw new InvalidPasswordException("Invalid username or password");
    }
    loginAttemptService.clearAttempts(user.getId());
    upgradePasswordHash(user, password);

    String accessToken = jwtService.generateAccessToken(user);
    String refreshToken = refreshTokenGenerator.generate();
    redisService.saveRefreshTokenForUser(user.getId(), refreshToken);

    return UserRestResponse.builder()
        .id(user.getId())
        .username(user.getUsername())
        .email(user.getEmail())
        .accessToken(accessToken)
        .refreshToken(refreshToken)
        .build();
  }

  @AuditLog
  public UserRestResponse loginByEmail(String email, String password) {
    UserEntity user = userRepository.findByEmail(email)
        .orElseThrow(() -> {
          log.error("message= Email not found, email={}", email);
          return new UserNotFoundException("Invalid email or password");
        });

    loginAttemptService.registerAttempt(user.getId());
    if (!passwordEncoder.matches(password, user.getPassword())) {
      log.error("message= Invalid password for email, email={}", email);
      throw new InvalidPasswordException("Invalid email or password");
    }
    loginAttemptService.clearAttempts(user.getId());
    upgradePasswordHash(user, password);

    String accessToken = jwtService.generateAccessToken(user);
    String refreshToken = refreshTokenGenerator.generate();
    redisService.saveRefreshTokenForUser(user.getId(), refreshToken);

    return UserRestResponse.builder()
        .id(user.getId())
        .username(user.getUsername())
        .email(user.getEmail())
        .accessToken(accessToken)
        .refreshToken(refreshToken)
        .build();
  }

  // The credentials are already verified, so a failure here must not reject the
  // login: the next one tries again.
  private void upgradePasswordHash(UserEntity user, String password) {
    try {
      userService.upgradePasswordHash(user, password);
    } catch (DataAccessException e) {
      log.warn("message= Could not upgrade password hash, userId={}", user.getId(), e);
    }
  }

  @AuditLog
  public UserRestResponse updatePassword(String accessToken, String currentPassword, String newPassword) {
    String userId = jwtService.extractUserId(accessToken);
    UserEntity user = userRepository.findById(userId)
        .orElseThrow(() -> {
          log.error("message= User not found for password update, userId={}", userId);
          return new UserNotFoundException(USER_NOT_FOUND_EXCEPTION);
        });

    // Shares the count with the login, or this would be a way around its lock.
    loginAttemptService.registerAttempt(userId);
    if (!passwordEncoder.matches(currentPassword, user.getPassword())) {
      log.error("message= Invalid current password on password update, userId={}", userId);
      throw new InvalidPasswordException("Current password is incorrect");
    }
    loginAttemptService.clearAttempts(userId);
    userService.updatePassword(userId, newPassword);

    // Whoever got in with the old password must not stay in. The caller goes on with the new tokens.
    redisService.deleteRefreshTokensOfUser(userId);
    jwtService.revokeAccessTokensOfUser(userId);
    jwtService.revokeAccessToken(accessToken);

    String newAccessToken = jwtService.generateAccessToken(user);
    String refreshToken = refreshTokenGenerator.generate();
    redisService.saveRefreshTokenForUser(user.getId(), refreshToken);

    return UserRestResponse.builder()
        .id(user.getId())
        .username(user.getUsername())
        .email(user.getEmail())
        .accessToken(newAccessToken)
        .refreshToken(refreshToken)
        .build();
  }

  @AuditLog
  public void logout(String refreshToken, String accessToken) {
    if (refreshToken != null && !refreshToken.isBlank()) {
      redisService.deleteRefreshToken(refreshToken);
    }
    if (accessToken != null && !accessToken.isBlank()) {
      jwtService.revokeAccessToken(accessToken);
    }
  }

  public boolean isAccessTokenValid(String accessToken) {
    return jwtService.isAccessTokenValid(accessToken);
  }

  @AuditLog
  public CheckUsernameResponse checkUsername(String username) {
    if (username == null || username.isBlank()) {
      return CheckUsernameResponse.builder().valid(false).reason(USERNAME_BLANK_REASON).build();
    }

    if (username.length() < USERNAME_MIN_LENGTH || username.length() > USERNAME_MAX_LENGTH) {
      return CheckUsernameResponse.builder().valid(false).reason(USERNAME_LENGTH_REASON).build();
    }

    if (userRepository.existsByUsername(username)) {
      return CheckUsernameResponse.builder().valid(false).reason(USERNAME_TAKEN_REASON).build();
    }

    return CheckUsernameResponse.builder().valid(true).build();
  }

  @AuditLog
  public CheckEmailResponse checkEmail(String email) {
    if (email == null || email.isBlank()) {
      return CheckEmailResponse.builder().valid(false).reason(EMAIL_BLANK_REASON).build();
    }

    if (email.length() > EMAIL_MAX_LENGTH) {
      return CheckEmailResponse.builder().valid(false).reason(EMAIL_LENGTH_REASON).build();
    }

    if (!EMAIL_PATTERN.matcher(email).matches()) {
      return CheckEmailResponse.builder().valid(false).reason(EMAIL_FORMAT_REASON).build();
    }

    if (userRepository.existsByEmail(email)) {
      return CheckEmailResponse.builder().valid(false).reason(EMAIL_TAKEN_REASON).build();
    }

    return CheckEmailResponse.builder().valid(true).build();
  }

  @AuditLog
  public UserInfoRestResponse obtainUserInfoFromToken(String accessToken) {
    return UserInfoRestResponse.builder()
        .id(jwtService.extractUserId(accessToken))
        .username(jwtService.extractUsername(accessToken))
        .email(jwtService.extractEmail(accessToken))
        .roles(jwtService.extractRoles(accessToken))
        .build();
  }

  @AuditLog
  public AccessTokenRefreshedResponse generateNewAccessToken(String refreshToken) {
    String userId = redisService.findUserIdByRefreshToken(refreshToken);

    if (userId == null) {
      log.error("message= Refresh token not found in Redis, token={}", refreshToken);
      throw new ForbiddenException(INVALID_REFRESH_TOKEN_EXCEPTION);
    }

    UserEntity user = userRepository.findById(userId)
        .orElseThrow(() -> {
          log.error("message= User not found during token refresh, userId={}", userId);
          return new UserNotFoundException(USER_NOT_FOUND_EXCEPTION);
        });

    String accessToken = jwtService.generateAccessToken(user);

    AccessTokenRefreshedResponse response = new AccessTokenRefreshedResponse();
    response.setAccessToken(accessToken);
    return response;
  }
}