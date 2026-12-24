package com.lynq.bff.config;

import feign.Client;
import feign.hc5.ApacheHttp5Client;
import org.apache.hc.client5.http.impl.DefaultHttpRequestRetryStrategy;
import org.apache.hc.client5.http.impl.classic.HttpClientBuilder;
import org.apache.hc.core5.http.HttpResponse;
import org.apache.hc.core5.http.HttpStatus;
import org.apache.hc.core5.http.protocol.HttpContext;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class FeignConfig {

  @Bean
  public Client apacheFeignClient() {
    return new ApacheHttp5Client(HttpClientBuilder.create()
        .setRetryStrategy(new NoRetryOnTooManyRequests())
        .build());
  }

  /**
   * The default strategy answers a 429 by sleeping for its Retry-After and trying again. lynq-iam
   * sends one of up to 15 minutes when an account is locked, and the caller has to be told now.
   */
  private static final class NoRetryOnTooManyRequests extends DefaultHttpRequestRetryStrategy {

    @Override
    public boolean retryRequest(HttpResponse response, int execCount, HttpContext context) {
      return response.getCode() != HttpStatus.SC_TOO_MANY_REQUESTS
          && super.retryRequest(response, execCount, context);
    }
  }
}
