package com.lynq.iam.controller.request;

import io.swagger.v3.oas.annotations.media.Schema;
import lombok.AllArgsConstructor;
import lombok.Getter;
import lombok.NoArgsConstructor;
import lombok.Setter;

@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Schema(description = "Tokens of the session to end. Both are optional: a session may have lost either one")
public class LogoutRequest {

  @Schema(description = "Opaque refresh token to delete")
  private String refreshToken;

  @Schema(description = "Access token to revoke for the rest of its lifetime")
  private String accessToken;

}
