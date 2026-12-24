package com.lynq.bff.ratelimit;

import jakarta.servlet.http.HttpServletRequest;
import java.util.Collections;
import java.util.List;

final class ClientIp {

  private static final String FORWARDED_FOR_HEADER = "X-Forwarded-For";

  private ClientIp() {
  }

  /**
   * The load balancer appends the address it saw at the end of X-Forwarded-For. Everything before
   * it was sent by the caller, who could change it on every request to get a fresh quota. This
   * assumes a single proxy in front: with another one, such as Cloudflare's, the last address would
   * be that proxy's.
   */
  static String of(HttpServletRequest request) {
    List<String> headers = Collections.list(request.getHeaders(FORWARDED_FOR_HEADER));
    if (headers.isEmpty()) {
      return request.getRemoteAddr();
    }
    String last = headers.getLast();
    String address = last.substring(last.lastIndexOf(',') + 1).trim();
    return address.isEmpty() ? request.getRemoteAddr() : address;
  }
}
