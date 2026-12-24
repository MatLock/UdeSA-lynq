package com.lynq.iam.repository;

import com.lynq.iam.model.UserEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Modifying;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.stereotype.Repository;

import java.util.Optional;

@Repository
public interface UserRepository extends JpaRepository<UserEntity, String> {

  boolean existsByUsername(String username);

  boolean existsByEmail(String email);

  Optional<UserEntity> findByUsername(String username);

  Optional<UserEntity> findByEmail(String email);

  // Only replaces the hash that was verified, so a password changed in the
  // meantime is never overwritten with the old one.
  @Modifying
  @Query("UPDATE UserEntity u SET u.password = :newHash WHERE u.id = :id AND u.password = :currentHash")
  int replacePasswordHash(@Param("id") String id, @Param("currentHash") String currentHash,
                          @Param("newHash") String newHash);
}