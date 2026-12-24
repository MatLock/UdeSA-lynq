package com.lynq.iam.service;

import com.lynq.iam.aspect.AuditLog;
import com.lynq.iam.model.Role;
import com.lynq.iam.model.UserEntity;
import com.lynq.iam.repository.UserRepository;
import jakarta.transaction.Transactional;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.Service;

import com.fasterxml.uuid.Generators;

import java.time.LocalDateTime;
import java.time.ZoneOffset;
import java.util.Set;

@Service
public class UserService {

  private final UserRepository userRepository;
  private final PasswordEncoder passwordEncoder;

  public UserService(UserRepository userRepository, PasswordEncoder passwordEncoder) {
    this.userRepository = userRepository;
    this.passwordEncoder = passwordEncoder;
  }

  @Transactional
  @AuditLog
  public UserEntity createUser(String username, String password, String email, Role role) {
    validateUniqueness(username, email);

    UserEntity user = UserEntity.builder()
        .id(Generators.timeBasedEpochGenerator().generate().toString())
        .username(username)
        .email(email)
        .password(passwordEncoder.encode(password))
        .creationDate(LocalDateTime.now(ZoneOffset.UTC))
        .roles(Set.of(role))
        .build();

    return userRepository.save(user);
  }

  @Transactional
  @AuditLog
  public void updatePassword(String userId, String password) {
    UserEntity user = userRepository.findById(userId)
        .orElseThrow(() -> new IllegalArgumentException("User not found"));
    user.setPassword(passwordEncoder.encode(password));
    userRepository.save(user);
  }

  /**
   * Rehashes a password that was just verified when its stored hash does not use
   * the current algorithm or settings. Login is the only moment this is possible,
   * because it is the only one where the raw password is known.
   */
  @Transactional
  public void upgradePasswordHash(UserEntity user, String password) {
    if (passwordEncoder.upgradeEncoding(user.getPassword())) {
      userRepository.replacePasswordHash(user.getId(), user.getPassword(), passwordEncoder.encode(password));
    }
  }

  private void validateUniqueness(String username, String email) {
    if (userRepository.existsByUsername(username)) {
      throw new IllegalArgumentException("Username already exists");
    }
    if (userRepository.existsByEmail(email)) {
      throw new IllegalArgumentException("Email already exists");
    }
  }
}
