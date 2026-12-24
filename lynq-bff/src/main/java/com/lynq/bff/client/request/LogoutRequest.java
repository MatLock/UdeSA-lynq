package com.lynq.bff.client.request;

import lombok.AllArgsConstructor;
import lombok.Getter;

@Getter
@AllArgsConstructor
public class LogoutRequest {

  private final String refreshToken;
  private final String accessToken;
}
