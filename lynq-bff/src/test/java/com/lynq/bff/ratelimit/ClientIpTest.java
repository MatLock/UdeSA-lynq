package com.lynq.bff.ratelimit;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.is;

import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockHttpServletRequest;

class ClientIpTest {

  private final MockHttpServletRequest request = new MockHttpServletRequest();

  @Test
  void trustsOnlyTheAddressTheLoadBalancerAppended() {
    request.addHeader("X-Forwarded-For", "1.1.1.1, 203.0.113.7");

    assertThat(ClientIp.of(request), is("203.0.113.7"));
  }

  @Test
  void usesTheLastHeaderWhenThereAreSeveral() {
    request.addHeader("X-Forwarded-For", "1.1.1.1");
    request.addHeader("X-Forwarded-For", "203.0.113.7");

    assertThat(ClientIp.of(request), is("203.0.113.7"));
  }

  @Test
  void fallsBackToTheConnectionAddress() {
    request.setRemoteAddr("192.0.2.1");

    assertThat(ClientIp.of(request), is("192.0.2.1"));
  }
}
