package com.lynq.bff.security;

import io.jsonwebtoken.Claims;
import io.jsonwebtoken.Jwts;
import io.jsonwebtoken.security.Keys;
import io.jsonwebtoken.security.MacAlgorithm;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Optional;
import javax.crypto.SecretKey;
import lombok.extern.log4j.Log4j2;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;

@Component
@Log4j2
public class JwtSignatureVerifier {

  /**
   * The only algorithm accepted. Left to itself, jjwt picks one by the length of the secret when
   * signing and takes whichever HMAC the token's header names when verifying.
   */
  private static final MacAlgorithm ALGORITHM = Jwts.SIG.HS256;

  private static final String USERNAME_CLAIM = "username";
  private static final String EMAIL_CLAIM = "email";
  private static final String ROLES_CLAIM = "roles";

  private final SecretKey signingKey;

  public JwtSignatureVerifier(@Value("${lynq.security.jwt.secret}") String secret) {
    this.signingKey = Keys.hmacShaKeyFor(secret.getBytes(StandardCharsets.UTF_8));
  }

  public Optional<VerifiedCaller> verify(String token) {
    if (token == null || token.isBlank()) {
      return Optional.empty();
    }
    try {
      Claims claims = Jwts.parser()
          .verifyWith(signingKey)
          .sig().clear().add(ALGORITHM).and()
          .build()
          .parseSignedClaims(token)
          .getPayload();

      String subject = claims.getSubject();
      if (subject == null || subject.isBlank()) {
        log.warn("message= Access token verified but carries no subject claim");
        return Optional.empty();
      }
      return Optional.of(new VerifiedCaller(subject,
          claims.get(USERNAME_CLAIM, String.class),
          claims.get(EMAIL_CLAIM, String.class),
          roles(claims)));
    } catch (Exception e) {
      log.warn("message= Access token signature verification failed, cause={}", e.getMessage());
      return Optional.empty();
    }
  }

  @SuppressWarnings("unchecked")
  private static List<String> roles(Claims claims) {
    Object roles = claims.get(ROLES_CLAIM);
    return roles instanceof List<?> ? List.copyOf((List<String>) roles) : List.of();
  }
}
