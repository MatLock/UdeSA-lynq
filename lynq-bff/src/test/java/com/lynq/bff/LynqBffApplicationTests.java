package com.lynq.bff;

import static org.hamcrest.MatcherAssert.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.is;
import static org.hamcrest.Matchers.not;
import static org.hamcrest.Matchers.startsWith;
import static org.mockserver.model.HttpRequest.request;
import static org.mockserver.model.HttpResponse.response;
import static org.mockserver.model.JsonBody.json;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.time.Instant;
import java.time.temporal.ChronoUnit;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockserver.model.MediaType;
import org.mockserver.model.NottableString;
import org.mockserver.model.Parameter;
import org.mockserver.model.JsonBody;
import org.mockserver.verify.VerificationTimes;
import org.springframework.boot.test.web.server.LocalServerPort;

class LynqBffApplicationTests extends AbstractE2ETest {

  private static final String CONTEXT_PATH = "/lynq-bff";

  private static final String AUTHORIZATION_HEADER = "Authorization";
  private static final String COOKIE_HEADER = "Cookie";
  private static final String SET_COOKIE_HEADER = "Set-Cookie";
  private static final String REQUEST_UUID_HEADER = "lynq-request-uuid";
  private static final String CONTENT_TYPE_HEADER = "Content-Type";
  private static final String APPLICATION_JSON = "application/json";
  private static final String REQUEST_UUID = "550e8400-e29b-41d4-a716-446655440000";

  private static final String USER_BODY = """
      {"success": true, "data": {"id": "11111111-1111-1111-1111-111111111111"}}""";

  private static final String JOB_ID = "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70";
  private static final String UPLOAD_URL_BODY = """
      {"success": true, "data": {"preSignedUrl": "https://s3.local/put", "fileId": "file-1"}}""";
  private static final String EMPTY_PAGE_BODY = """
      {"success": true, "data": {"content": [], "page": 2, "size": 5, "totalElements": 0}}""";
  private static final String CREATED_JOB_BODY = """
      {"success": true, "data": {"jobId": "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70", \
"title": "Senior Backend Engineer"}}""";
  private static final String JOB_DETAILS_BODY = """
      {"success": true, "data": {"jobId": "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70", \
"title": "Senior Backend Engineer", "alreadyApplied": false}}""";
  private static final String STORED_FILE_BODY = """
      {"success": true, "data": {"fileId": "file-1", "uploadUrl": "https://s3.local/put"}}""";
  private static final String COMPANY_ONLY_REFUSAL_BODY = """
      {"success": false, "reason": "Only users of type COMPANY can perform this action"}""";
  private static final String CANDIDATE_ONLY_REFUSAL_BODY = """
      {"success": false, "reason": "Only users of type CANDIDATE can perform this action"}""";
  private static final String TIME_TO_FILL_BODY = """
      {"success": true, "data": {"n": 2, "median": null, "p25": null, "p75": null, \
"insufficientData": true, "externalJobPosts": 1, "expiredByPolicy": 3, \
"expiredAfterDays": 25, "daysOpen": 9, "overall": {"n": 40, "median": 21.0, "p25": 14.0, \
"p75": 30.0, "insufficientData": false}}}""";
  private static final String BENCHMARK_BODY = """
      {"success": true, "data": {"snapshotOn": "2026-10-03", "marketFit": 61, "jobsScored": 40, \
"aboveThresholdPct": 55, "reachThreshold": 60, "peerPercentile": 72, "peerGroupSize": 38, \
"skillUnlocks": [{"skill": "Kafka", "jobsUnlocked": 4}], "series": []}}""";
  private static final String MARKET_BODY = """
      {"success": true, "data": {"snapshotOn": "2026-10-03", "openJobPosts": 30, \
"skillDemand": [{"skill": "Java", "openJobPosts": 14, "weeklyChange": 4}], \
"salary": {"currency": "USD", "rows": []}, \
"publishedPerWeek": [{"weekStart": "2026-09-21", "jobPosts": 4}]}}""";
  private static final String COMPANY_DETAIL_BODY = """
      {"success": true, "data": {"id": "22222222-2222-2222-2222-222222222222", "name": "Nimbus", \
"jobs": [{"id": "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70", "title": "Backend", \
"description": "Java y Spring.", "jobStatus": "OPEN"}]}}""";
  private static final String COMPANY_JOBS_BODY = """
      {"success": true, "data": {"jobs": [{"jobId": "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70", \
"title": "Backend", "status": "OPEN", "publishedOn": "2026-09-20", "applications": 6, \
"medianScore": 66.0, "insufficientData": false}]}}""";
  private static final String SALARY_BODY = """
      {"success": true, "data": {"positionSalary": {"n": 8, "median": 1500000.0, \
"currency": "ARS", "insufficientData": false}, "peersExpectedSalary": {"n": 2, \
"currency": "ARS", "insufficientData": true}}}""";

  private static final String RESUME_ID = "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a60";
  private static final String RESUME_ALIAS_PATH = "/dmz/user/resume/" + RESUME_ID + "/alias";
  private static final String RESUME_ALIAS_BODY = """
      {"alias": "Backend roles"}""";
  private static final String RESUME_WITH_ALIAS_BODY = """
      {"success": true, "data": {"id": "018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a60", "alias": "Backend roles"}}""";

  private static final String LOGIN_BODY = """
      {"email": "jane@lynq.com", "password": "s3cr3tpass"}""";
  private static final String SESSION_BODY = """
      {"success": true, "data": {"id": "11111111-1111-1111-1111-111111111111", "accessToken": "eyJhbGciOiJIUzI1NiJ9.access.token", "refreshToken": "opaque-refresh-token"}}""";
  private static final String AVAILABILITY_BODY = """
      {"success": true, "data": {"valid": false, "reason": "Username is already taken"}}""";
  private static final String OPAQUE_REFRESH_TOKEN = "8f14e45f-ceea-467a-9ae4-9b3f4a1c2d3e";
  private static final String SESSION_REFRESH_TOKEN = "opaque-refresh-token";
  private static final String REGISTER_BODY = """
      {"username": "janedoe", "email": "jane@lynq.com", "password": "s3cr3tpass", \
"role": "R_CANDIDATE"}""";
  private static final String PASSWORD_UPDATE_BODY = """
      {"currentPassword": "s3cretpass", "newPassword": "an0th3rpass"}""";
  private static final String INVALID_CREDENTIALS_BODY = """
      {"success": false, "reason": "Invalid password"}""";

  private static final String USER_ID_HEADER = "user-id";
  private static final String COMPANY_ID_HEADER = "company-id";

  private static final String TOKEN_SUBJECT = "11111111-1111-1111-1111-111111111111";
  private static final String SPOOFED_USER_ID = "99999999-9999-9999-9999-999999999999";

  @LocalServerPort
  private int port;

  private static final ObjectMapper JSON = new ObjectMapper();

  private final HttpClient httpClient = HttpClient.newHttpClient();
  private String accessToken;

  @BeforeEach
  void setUp() {
    lynqIamMock.reset();
    lynqBackendMock.reset();
    lynqLlmMock.reset();
    lynqFileStorageMock.reset();
    lynqAnalyticsMock.reset();
    accessToken = validAccessToken();
  }

  @Test
  void relaysTheAuthenticatedUserFromLynqBackend() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(USER_BODY));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user", null);

    assertThat(response.statusCode(), is(200));
    assertThat(payloadOf(response).path("success").asBoolean(), is(true));
    assertThat(dataField(response, "id"), is(TOKEN_SUBJECT));
    assertThat(response.headers().firstValue(CONTENT_TYPE_HEADER).orElseThrow(),
        containsString(APPLICATION_JSON));
  }

  @Test
  void forwardsTheAuthorizationAndRequestUuidHeadersToTheDmzService() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user"))
        .respond(response().withStatusCode(200).withBody(USER_BODY));

    send("GET", CONTEXT_PATH + "/user", null);

    lynqBackendMock.verify(request()
        .withMethod("GET")
        .withPath("/dmz/user")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID), VerificationTimes.once());
  }

  @Test
  void sendsTheDeclaredQueryParameterToLynqBackend() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user/generate-upload-image"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(UPLOAD_URL_BODY));

    HttpResponse<String> response = send(
        "GET", CONTEXT_PATH + "/user/generate-upload-image?file-name=avatar.png", null);

    assertThat(response.statusCode(), is(200));
    lynqBackendMock.verify(request()
        .withMethod("GET")
        .withPath("/dmz/user/generate-upload-image")
        .withQueryStringParameter(Parameter.param("file-name", "avatar.png")),
        VerificationTimes.once());
  }

  @Test
  void sendsTheDeclaredPagingParametersAndDropsWhateverTheRouteDoesNotName() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/job"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(EMPTY_PAGE_BODY));

    send("GET", CONTEXT_PATH + "/job?page=2&size=5&skills=Java&skills=Spring", null);

    lynqBackendMock.verify(request()
        .withMethod("GET")
        .withPath("/dmz/job")
        .withQueryStringParameter(Parameter.param("page", "2"))
        .withQueryStringParameter(Parameter.param("size", "5")),
        VerificationTimes.once());
    lynqBackendMock.verify(request()
        .withPath("/dmz/job")
        .withQueryStringParameter(Parameter.param("skills", "Java")),
        VerificationTimes.exactly(0));
  }

  @Test
  void sendsTheTypedJobBodyToLynqBackend() throws Exception {
    useRoles("R_COMPANY");
    String requestBody = """
        {"title": "Senior Backend Engineer", "workType": "REMOTE"}""";
    lynqBackendMock.when(request().withMethod("POST").withPath("/dmz/job"))
        .respond(response().withStatusCode(201)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(CREATED_JOB_BODY));

    HttpResponse<String> response = send("POST", CONTEXT_PATH + "/job", requestBody);

    assertThat(response.statusCode(), is(201));
    assertThat(dataField(response, "jobId"), is(JOB_ID));
    lynqBackendMock.verify(request()
        .withMethod("POST")
        .withPath("/dmz/job")
        .withBody(json(requestBody)), VerificationTimes.once());
  }

  @Test
  void proxiesPatchWhichFeignsDefaultHttpUrlConnectionClientCouldNotIssue() throws Exception {
    String requestBody = """
        {"fullName": "Jane Q. Doe"}""";
    lynqBackendMock.when(request().withMethod("PATCH").withPath("/dmz/user"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(USER_BODY));

    HttpResponse<String> response = send("PATCH", CONTEXT_PATH + "/user", requestBody);

    assertThat(response.statusCode(), is(200));
    assertThat(dataField(response, "id"), is(TOKEN_SUBJECT));
    lynqBackendMock.verify(request()
        .withMethod("PATCH")
        .withPath("/dmz/user")
        .withBody(json(requestBody)), VerificationTimes.once());
  }

  @Test
  void proxiesDeleteAndKeepsABodilessAnswerBodiless() throws Exception {
    lynqFileStorageMock.when(request().withMethod("DELETE").withPath("/dmz/files/some-file-id"))
        .respond(response().withStatusCode(204));

    HttpResponse<String> response =
        send("DELETE", CONTEXT_PATH + "/files/some-file-id", null);

    assertThat(response.statusCode(), is(204));
    assertThat(response.body(), is(""));
  }

  @Test
  void routesToLynqLlmOnTheMlPrefix() throws Exception {
    String llmBody = """
        {"success": true, "data": {"language": "en"}}""";
    lynqLlmMock.when(request().withMethod("POST").withPath("/dmz/detect-language"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(llmBody));

    HttpResponse<String> response = send("POST", CONTEXT_PATH + "/detect-language", "{}");

    assertThat(response.statusCode(), is(200));
    assertThat(dataField(response, "language"), is("en"));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void relaysSkillEnhanceStraightToLynqLlmWithoutGoingThroughLynqBackend() throws Exception {
    String llmBody = """
        {"success": true, "data": {"skills": ["Java", "Spring"]}}""";
    lynqLlmMock.when(request().withMethod("POST").withPath("/dmz/skill-enhance"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(llmBody));

    HttpResponse<String> response = send("POST", CONTEXT_PATH + "/skill-enhance", "{}");

    assertThat(response.statusCode(), is(200));
    assertThat(payloadOf(response).path("data").path("skills").get(0).asText(), is("Java"));
    lynqLlmMock.verify(request()
        .withPath("/dmz/skill-enhance")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken), VerificationTimes.once());
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void relaysResumeSkillExtractionKeepingTheMultiSegmentPathAndLanguageParam() throws Exception {
    String llmBody = """
        {"success": true, "data": {"skills": ["Java"], "tools": [], "soft": []}}""";
    lynqLlmMock.when(request().withMethod("POST").withPath("/dmz/resume/skill-extraction"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(llmBody));

    HttpResponse<String> response =
        send("POST", CONTEXT_PATH + "/resume/skill-extraction?language=es", "{}");

    assertThat(response.statusCode(), is(200));
    assertThat(payloadOf(response).path("data").path("skills").get(0).asText(), is("Java"));
    lynqLlmMock.verify(request()
        .withPath("/dmz/resume/skill-extraction")
        .withQueryStringParameter(Parameter.param("language", "es"))
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken), VerificationTimes.once());
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void refusesTheLynqLlmEvaluationsThatLynqBackendOwns() throws Exception {
    for (String endpoint : new String[] {"upskilling_suggestion", "candidate-explanation"}) {
      HttpResponse<String> response = send("POST", CONTEXT_PATH + "/" + endpoint, "{}");

      assertThat(response.statusCode(), is(403));
      assertThat(response.body(), containsString("built from lynq-backend's data"));
    }
    lynqLlmMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void refusesTheLynqLlmEndpointsThatFetchACallerSuppliedUrl() throws Exception {
    for (String endpoint : new String[] {"parse-resume", "resume-template-creation"}) {
      HttpResponse<String> response = send("POST", CONTEXT_PATH + "/" + endpoint, "{}");

      assertThat(response.statusCode(), is(403));
      assertThat(response.body(), containsString("caller-supplied URL"));
    }
    lynqLlmMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void relaysTheResumeAliasAssignmentToLynqBackend() throws Exception {
    lynqBackendMock.when(request().withMethod("PUT").withPath(RESUME_ALIAS_PATH))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(RESUME_WITH_ALIAS_BODY));

    HttpResponse<String> response = send(
        "PUT", CONTEXT_PATH + "/resume/" + RESUME_ID + "/alias", RESUME_ALIAS_BODY);

    assertThat(response.statusCode(), is(200));
    assertThat(response.body(), containsString("\"alias\":\"Backend roles\""));
    lynqBackendMock.verify(request()
        .withMethod("PUT")
        .withPath(RESUME_ALIAS_PATH)
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID)
        .withBody(json(RESUME_ALIAS_BODY)), VerificationTimes.once());
  }

  @Test
  void refusesTheResumeAliasWhenTheTokenDoesNotCarryTheCandidateRole() throws Exception {
    useRoles("R_COMPANY");

    HttpResponse<String> response = send(
        "PUT", CONTEXT_PATH + "/resume/" + RESUME_ID + "/alias", RESUME_ALIAS_BODY);

    assertThat(response.statusCode(), is(403));
    assertThat(response.body(), containsString("CANDIDATE"));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void rejectsABlankResumeAliasWithoutCallingLynqBackend() throws Exception {
    HttpResponse<String> response = send(
        "PUT", CONTEXT_PATH + "/resume/" + RESUME_ID + "/alias", """
            {"alias": "   "}""");

    assertThat(response.statusCode(), is(400));
    assertThat(response.body(), containsString("alias is required"));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void answersBadGatewayWhenLynqBackendCannotSaveTheAlias() throws Exception {
    lynqBackendMock.when(request().withMethod("PUT").withPath(RESUME_ALIAS_PATH))
        .respond(response().withStatusCode(500));

    HttpResponse<String> response = send(
        "PUT", CONTEXT_PATH + "/resume/" + RESUME_ID + "/alias", RESUME_ALIAS_BODY);

    assertThat(response.statusCode(), is(502));
    // The gateway's 502 handler answers with its generic reason, never with the
    // downstream detail.
    assertThat(response.body(), containsString("Downstream service is unavailable"));
  }

  @Test
  void relaysTheCallersBearerToLynqFileStorageSoItResolvesThemItself() throws Exception {
    lynqFileStorageMock.when(request().withMethod("POST").withPath("/dmz/files/upload-url"))
        .respond(response().withStatusCode(201)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(STORED_FILE_BODY));

    send("POST", CONTEXT_PATH + "/files/upload-url", "{}");

    lynqFileStorageMock.verify(request()
        .withPath("/dmz/files/upload-url")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken), VerificationTimes.once());
  }

  @Test
  void neverRelaysAClientSuppliedUserIdOrCompanyId() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(USER_BODY));

    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/user"))
        .header(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .header(USER_ID_HEADER, SPOOFED_USER_ID)
        .header(COMPANY_ID_HEADER, "22222222-2222-2222-2222-222222222222")
        .GET()
        .build();
    httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    lynqBackendMock.verify(request()
        .withPath("/dmz/user")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken), VerificationTimes.once());
    lynqBackendMock.verify(request()
        .withPath("/dmz/user")
        .withHeader(USER_ID_HEADER), VerificationTimes.exactly(0));
    lynqBackendMock.verify(request()
        .withPath("/dmz/user")
        .withHeader(COMPANY_ID_HEADER), VerificationTimes.exactly(0));
  }

  @Test
  void routesToLynqFileStorageOnTheFileStoragePrefix() throws Exception {
    lynqFileStorageMock.when(request().withMethod("POST").withPath("/dmz/files/upload-url"))
        .respond(response().withStatusCode(201)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(STORED_FILE_BODY));

    HttpResponse<String> response =
        send("POST", CONTEXT_PATH + "/files/upload-url", "{}");

    assertThat(response.statusCode(), is(201));
    assertThat(dataField(response, "fileId"), is("file-1"));
    lynqFileStorageMock.verify(request()
        .withMethod("POST")
        .withPath("/dmz/files/upload-url"), VerificationTimes.once());
  }

  @Test
  void passesADownstreamErrorStatusAndItsReasonBack() throws Exception {
    String errorBody = """
        {"success": false, "reason": "User not found"}""";
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user"))
        .respond(response().withStatusCode(404)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(errorBody));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user", null);

    assertThat(response.statusCode(), is(404));
    assertThat(payloadOf(response).path("success").asBoolean(), is(false));
    assertThat(payloadOf(response).path("reason").asText(), is("User not found"));
  }

  @Test
  void echoesTheRequestUuidHeaderExactlyOnce() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/user"))
        .respond(response().withStatusCode(200)
            .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID)
            .withBody(USER_BODY));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user", null);

    assertThat(response.headers().allValues(REQUEST_UUID_HEADER).size(), is(1));
    assertThat(response.headers().firstValue(REQUEST_UUID_HEADER).orElseThrow(), is(REQUEST_UUID));
  }

  @Test
  void returnsUnauthorizedWhenTheAuthorizationHeaderIsMissing() throws Exception {
    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/user"))
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .GET()
        .build();

    HttpResponse<String> response =
        httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    assertThat(response.statusCode(), is(401));
    assertThat(response.body(), containsString("Missing Authorization header"));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void returnsUnauthorizedWhenTheTokenWasSignedWithAnotherSecret() throws Exception {
    accessToken = accessToken(
        "0000000000000000000000000000000000000000000000000000000000000000",
        Instant.now().plus(15, ChronoUnit.MINUTES));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user", null);

    assertThat(response.statusCode(), is(401));
    assertThat(response.body(), containsString("Invalid or expired access token"));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void returnsUnauthorizedWhenTheTokenHasExpired() throws Exception {
    accessToken = accessToken(JWT_SECRET, Instant.now().minus(1, ChronoUnit.MINUTES));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user", null);

    assertThat(response.statusCode(), is(401));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void returnsForbiddenWhenTheRequestUuidHeaderIsMissing() throws Exception {
    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/user"))
        .header(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .GET()
        .build();

    HttpResponse<String> response =
        httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    assertThat(response.statusCode(), is(403));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void returnsMethodNotAllowedForAVerbTheRouteDoesNotDeclare() throws Exception {
    HttpResponse<String> response = send("PUT", CONTEXT_PATH + "/user", "{}");

    assertThat(response.statusCode(), is(405));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void passesAnUnstubbedDownstreamPathBackAsItsOwn404() throws Exception {
    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/user/unknown-endpoint", null);

    assertThat(response.statusCode(), is(404));
    lynqBackendMock.verify(request().withPath("/dmz/user/unknown-endpoint"),
        VerificationTimes.once());
  }

  @Test
  void answers404ForAResourceTheGatewayDoesNotRoute() throws Exception {
    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/not-a-resource", null);

    assertThat(response.statusCode(), is(404));
    lynqBackendMock.verify(request(), VerificationTimes.exactly(0));
    lynqLlmMock.verify(request(), VerificationTimes.exactly(0));
    lynqFileStorageMock.verify(request(), VerificationTimes.exactly(0));
    lynqAnalyticsMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void relaysTheEmailLoginToLynqIamWithoutAnyAccessToken() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/login/email", LOGIN_BODY);

    assertThat(response.statusCode(), is(200));
    assertThat(dataField(response, "accessToken"), is("eyJhbGciOiJIUzI1NiJ9.access.token"));
    assertThat(payloadOf(response).path("data").has("refreshToken"), is(false));
    lynqIamMock.verify(request()
        .withMethod("POST")
        .withPath("/auth/login/email")
        .withBody(json(LOGIN_BODY))
        .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID), VerificationTimes.once());
  }

  @Test
  void setsTheRefreshTokenAsAnHttpOnlySessionCookieScopedToTheAuthRoutes() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/login/email", LOGIN_BODY);

    String cookie = response.headers().firstValue(SET_COOKIE_HEADER).orElseThrow();
    assertThat(cookie, startsWith("lynq_refresh=" + SESSION_REFRESH_TOKEN + ";"));
    assertThat(cookie, containsString("Path=" + CONTEXT_PATH + "/auth"));
    assertThat(cookie, containsString("HttpOnly"));
    assertThat(cookie, containsString("SameSite=Strict"));
    assertThat(cookie, not(containsString("Max-Age")));
    assertThat(cookie, not(containsString("Domain")));
  }

  @Test
  void setsAPersistentRefreshCookieWhenTheLoginIsRemembered() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpResponse<String> response = sendAnonymous(
        "POST", CONTEXT_PATH + "/auth/login/email?remember=true", LOGIN_BODY);

    String cookie = response.headers().firstValue(SET_COOKIE_HEADER).orElseThrow();
    assertThat(cookie, containsString("Max-Age=2592000"));
  }

  @Test
  void relaysTheRegistrationToLynqIam() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/register"))
        .respond(response().withStatusCode(201)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/register", REGISTER_BODY);

    assertThat(response.statusCode(), is(201));
    assertThat(dataField(response, "id"), is(TOKEN_SUBJECT));
    lynqIamMock.verify(request().withMethod("POST").withPath("/auth/register")
        .withBody(json(REGISTER_BODY)), VerificationTimes.once());
  }

  @Test
  void relaysTheRefreshCookieToLynqIamAsTheBearerCredential() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/refresh"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/auth/refresh"))
        .header(COOKIE_HEADER, "lynq_refresh=" + OPAQUE_REFRESH_TOKEN)
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .POST(HttpRequest.BodyPublishers.noBody())
        .build();

    HttpResponse<String> response =
        httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    assertThat(response.statusCode(), is(200));
    lynqIamMock.verify(request()
        .withMethod("POST")
        .withPath("/auth/refresh")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + OPAQUE_REFRESH_TOKEN),
        VerificationTimes.once());
  }

  @Test
  void returnsUnauthorizedWhenTheRefreshCarriesNoCookie() throws Exception {
    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/refresh", null);

    assertThat(response.statusCode(), is(401));
    assertThat(response.body(), containsString("Missing refresh token cookie"));
    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void expiresTheRefreshCookieOnLogoutWithoutCallingLynqIamWhenThereAreNoTokens() throws Exception {
    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/logout", null);

    assertThat(response.statusCode(), is(204));
    String cookie = response.headers().firstValue(SET_COOKIE_HEADER).orElseThrow();
    assertThat(cookie, startsWith("lynq_refresh=;"));
    assertThat(cookie, containsString("Max-Age=0"));
    assertThat(cookie, containsString("Path=" + CONTEXT_PATH + "/auth"));
    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void limitsTheLoginsPerClientAddressEvenIfTheCallerForgesTheForwardedHeader() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    for (int attempt = 0; attempt < 10; attempt++) {
      assertThat(loginFrom("10.0.0." + attempt + ", 203.0.113.7").statusCode(), is(200));
    }
    HttpResponse<String> rejected = loginFrom("10.0.0.99, 203.0.113.7");

    assertThat(rejected.statusCode(), is(429));
    assertThat(rejected.headers().firstValue("Retry-After").isPresent(), is(true));
    assertThat(loginFrom("203.0.113.8").statusCode(), is(200));
  }

  @Test
  void relaysTheAccountLockOfLynqIam() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(429)
            .withHeader("Retry-After", "840")
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody("{\"success\": false, \"reason\": \"locked\"}"));

    HttpResponse<String> response = loginFrom("203.0.113.9");

    assertThat(response.statusCode(), is(429));
    assertThat(response.headers().firstValue("Retry-After").orElseThrow(), is("840"));
    assertThat(response.body(), containsString("locked"));
  }

  private HttpResponse<String> loginFrom(String forwardedFor) throws Exception {
    return httpClient.send(HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/auth/login/email"))
        .header("X-Forwarded-For", forwardedFor)
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .header(CONTENT_TYPE_HEADER, APPLICATION_JSON)
        .POST(HttpRequest.BodyPublishers.ofString(LOGIN_BODY))
        .build(), HttpResponse.BodyHandlers.ofString());
  }

  @Test
  void relaysTheTokensToLynqIamOnLogout() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/logout"))
        .respond(response().withStatusCode(204));

    HttpResponse<String> response = logoutWithTokens();

    assertThat(response.statusCode(), is(204));
    assertThat(response.headers().firstValue(SET_COOKIE_HEADER).orElseThrow(),
        containsString("Max-Age=0"));
    lynqIamMock.verify(request().withMethod("POST").withPath("/auth/logout").withBody(json(
        "{\"refreshToken\": \"" + OPAQUE_REFRESH_TOKEN + "\", \"accessToken\": \"expired-token\"}")),
        VerificationTimes.once());
  }

  @Test
  void expiresTheRefreshCookieOnLogoutEvenWhenLynqIamFails() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/logout"))
        .respond(response().withStatusCode(500));

    HttpResponse<String> response = logoutWithTokens();

    assertThat(response.statusCode(), is(204));
    assertThat(response.headers().firstValue(SET_COOKIE_HEADER).orElseThrow(),
        containsString("Max-Age=0"));
  }

  private HttpResponse<String> logoutWithTokens() throws Exception {
    return httpClient.send(HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/auth/logout"))
        .header(COOKIE_HEADER, "lynq_refresh=" + OPAQUE_REFRESH_TOKEN)
        .header(AUTHORIZATION_HEADER, "Bearer expired-token")
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .POST(HttpRequest.BodyPublishers.noBody())
        .build(), HttpResponse.BodyHandlers.ofString());
  }

  @Test
  void relaysTheUsernameAvailabilityCheckWithItsQueryParameter() throws Exception {
    lynqIamMock.when(request().withMethod("GET").withPath("/auth/check-username"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(AVAILABILITY_BODY));

    HttpResponse<String> response = sendAnonymous(
        "GET", CONTEXT_PATH + "/auth/check-username?username=janedoe", null);

    assertThat(response.statusCode(), is(200));
    assertThat(payloadOf(response).path("data").path("valid").asBoolean(), is(false));
    assertThat(dataField(response, "reason"), is("Username is already taken"));
    lynqIamMock.verify(request()
        .withMethod("GET")
        .withPath("/auth/check-username")
        .withQueryStringParameter(new Parameter("username", "janedoe")), VerificationTimes.once());
  }

  @Test
  void relaysThePasswordUpdateOnceTheAccessTokenSignatureChecksOut() throws Exception {
    lynqIamMock.when(request().withMethod("PATCH").withPath("/auth/update-password"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SESSION_BODY));

    HttpResponse<String> response =
        send("PATCH", CONTEXT_PATH + "/auth/update-password", PASSWORD_UPDATE_BODY);

    assertThat(response.statusCode(), is(200));
    assertThat(dataField(response, "id"), is(TOKEN_SUBJECT));
    lynqIamMock.verify(request()
        .withMethod("PATCH")
        .withPath("/auth/update-password")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .withBody(JsonBody.json(PASSWORD_UPDATE_BODY)), VerificationTimes.once());
  }

  @Test
  void refusesThePasswordUpdateWhenTheTokenWasSignedWithAnotherSecret() throws Exception {
    accessToken = accessToken(
        "0000000000000000000000000000000000000000000000000000000000000000",
        Instant.now().plus(15, ChronoUnit.MINUTES));

    HttpResponse<String> response =
        send("PATCH", CONTEXT_PATH + "/auth/update-password", PASSWORD_UPDATE_BODY);

    assertThat(response.statusCode(), is(401));
    assertThat(response.body(), containsString("Invalid or expired access token"));
    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void dropsAClientSuppliedUserIdHeaderInsteadOfRelayingItToLynqIam() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(200).withBody(SESSION_BODY));

    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/auth/login/email"))
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .header(CONTENT_TYPE_HEADER, APPLICATION_JSON)
        .header(USER_ID_HEADER, SPOOFED_USER_ID)
        .POST(HttpRequest.BodyPublishers.ofString(LOGIN_BODY))
        .build();

    httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    lynqIamMock.verify(request()
        .withPath("/auth/login/email")
        .withHeader(NottableString.not(USER_ID_HEADER)), VerificationTimes.once());
  }

  @Test
  void passesALynqIamErrorStatusAndItsReasonBack() throws Exception {
    lynqIamMock.when(request().withMethod("POST").withPath("/auth/login/email"))
        .respond(response().withStatusCode(403)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(INVALID_CREDENTIALS_BODY));

    HttpResponse<String> response =
        sendAnonymous("POST", CONTEXT_PATH + "/auth/login/email", LOGIN_BODY);

    assertThat(response.statusCode(), is(403));
    assertThat(payloadOf(response).path("success").asBoolean(), is(false));
    assertThat(payloadOf(response).path("reason").asText(), is("Invalid password"));
  }

  @Test
  void doesNotRelayTheAuthRoutesNoBrowserCalls() throws Exception {
    assertThat(send("GET", CONTEXT_PATH + "/auth/validate", null).statusCode(), is(404));
    assertThat(send("GET", CONTEXT_PATH + "/auth/user-info", null).statusCode(), is(404));

    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void doesNotRelayAMappedAuthPathUnderAVerbItDoesNotOpen() throws Exception {
    HttpResponse<String> response =
        sendAnonymous("GET", CONTEXT_PATH + "/auth/login/email", null);

    assertThat(response.statusCode(), is(405));
    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void stillRequiresTheRequestUuidHeaderOnAPublicAuthRoute() throws Exception {
    HttpRequest httpRequest = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + CONTEXT_PATH + "/auth/login/email"))
        .header(CONTENT_TYPE_HEADER, APPLICATION_JSON)
        .POST(HttpRequest.BodyPublishers.ofString(LOGIN_BODY))
        .build();

    HttpResponse<String> response =
        httpClient.send(httpRequest, HttpResponse.BodyHandlers.ofString());

    assertThat(response.statusCode(), is(403));
    lynqIamMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void relaysARoleScopedRouteAndPassesLynqBackendsRefusalBack() throws Exception {
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/job/mine"))
        .respond(response().withStatusCode(403)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(COMPANY_ONLY_REFUSAL_BODY));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/job/mine", null);

    assertThat(response.statusCode(), is(403));
    assertThat(response.body(), containsString("COMPANY"));
    lynqBackendMock.verify(request()
        .withMethod("GET")
        .withPath("/dmz/job/mine")
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken), VerificationTimes.once());
  }

  @Test
  void relaysARelayedRouteWhateverTheRoleIs() throws Exception {
    useRoles("R_COMPANY");
    lynqBackendMock.when(request().withMethod("GET").withPath("/dmz/job/018f9c3a/details"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(JOB_DETAILS_BODY));

    HttpResponse<String> response = send("GET", CONTEXT_PATH + "/job/018f9c3a/details", null);

    assertThat(response.statusCode(), is(200));
    assertThat(dataField(response, "jobId"), is(JOB_ID));
  }

  @Test
  void relaysTheTimeToFillToLynqAnalyticsWithTheCallersHeaders() throws Exception {
    useRoles("R_COMPANY");
    String path = "/dmz/analytics/job/" + JOB_ID + "/time-to-fill";
    lynqAnalyticsMock.when(request().withMethod("GET").withPath(path))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(TIME_TO_FILL_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/job/" + JOB_ID + "/time-to-fill", null);

    assertThat(response.statusCode(), is(200));
    assertThat(payloadOf(response).path("data").path("insufficientData").asBoolean(), is(true));
    assertThat(payloadOf(response).path("data").path("externalJobPosts").asInt(), is(1));
    assertThat(payloadOf(response).path("data").path("expiredByPolicy").asInt(), is(3));
    assertThat(payloadOf(response).path("data").path("expiredAfterDays").asInt(), is(25));
    assertThat(payloadOf(response).path("data").path("daysOpen").asLong(), is(9L));
    assertThat(payloadOf(response).path("data").path("overall").path("median").asDouble(),
        is(21.0));
    assertThat(payloadOf(response).path("data").path("overall").path("n").asInt(), is(40));
    lynqAnalyticsMock.verify(request()
        .withMethod("GET")
        .withPath(path)
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID), VerificationTimes.once());
  }

  @Test
  void relaysTheSalaryInsightsWithBothBlocks() throws Exception {
    lynqAnalyticsMock.when(request().withMethod("GET")
            .withPath("/dmz/analytics/job/" + JOB_ID + "/salary"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(SALARY_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/job/" + JOB_ID + "/salary", null);

    assertThat(response.statusCode(), is(200));
    JsonNode data = payloadOf(response).path("data");
    assertThat(data.path("positionSalary").path("currency").asText(), is("ARS"));
    assertThat(data.path("peersExpectedSalary").path("insufficientData").asBoolean(), is(true));
  }

  @Test
  void passesLynqAnalyticsRefusalOfTheStandingBack() throws Exception {
    useRoles("R_COMPANY");
    lynqAnalyticsMock.when(request().withMethod("GET")
            .withPath("/dmz/analytics/job/" + JOB_ID + "/standing"))
        .respond(response().withStatusCode(403)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(CANDIDATE_ONLY_REFUSAL_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/job/" + JOB_ID + "/standing", null);

    assertThat(response.statusCode(), is(403));
    assertThat(payloadOf(response).path("reason").asText(),
        is("Only users of type CANDIDATE can perform this action"));
  }

  @Test
  void relaysTheBenchmarkOfTheCallerWithTheCallersHeaders() throws Exception {
    String path = "/dmz/analytics/candidate/me/benchmark";
    lynqAnalyticsMock.when(request().withMethod("GET").withPath(path))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(BENCHMARK_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/candidate/me/benchmark", null);

    assertThat(response.statusCode(), is(200));
    JsonNode data = payloadOf(response).path("data");
    assertThat(data.path("snapshotOn").asText(), is("2026-10-03"));
    assertThat(data.path("peerPercentile").asInt(), is(72));
    assertThat(data.path("skillUnlocks").path(0).path("skill").asText(), is("Kafka"));
    lynqAnalyticsMock.verify(request()
        .withMethod("GET")
        .withPath(path)
        .withHeader(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .withHeader(REQUEST_UUID_HEADER, REQUEST_UUID), VerificationTimes.once());
  }

  @Test
  void relaysTheMarketWithTheRequestedCurrency() throws Exception {
    lynqAnalyticsMock.when(request().withMethod("GET").withPath("/dmz/analytics/market")
            .withQueryStringParameter("currency", "USD"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(MARKET_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/market?currency=USD", null);

    assertThat(response.statusCode(), is(200));
    JsonNode data = payloadOf(response).path("data");
    assertThat(data.path("salary").path("currency").asText(), is("USD"));
    assertThat(data.path("skillDemand").path(0).path("weeklyChange").asInt(), is(4));
    assertThat(data.path("publishedPerWeek").path(0).path("weekStart").asText(),
        is("2026-09-21"));
  }

  @Test
  void readsTheCompanyDetailWithItsJobPosts() throws Exception {
    lynqBackendMock.when(request().withMethod("GET")
            .withPath("/dmz/company/22222222-2222-2222-2222-222222222222"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(COMPANY_DETAIL_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/company/22222222-2222-2222-2222-222222222222", null);

    assertThat(response.statusCode(), is(200));
    JsonNode job = payloadOf(response).path("data").path("jobs").path(0);
    assertThat(job.path("id").asText(), is("018f9c3a-2b1d-7c4e-9a6f-1e2d3c4b5a70"));
    assertThat(job.path("description").asText(), is("Java y Spring."));
    assertThat(job.path("jobStatus").asText(), is("OPEN"));
  }

  @Test
  void relaysTheJobPostsOfTheCallingCompany() throws Exception {
    useRoles("R_COMPANY");
    lynqAnalyticsMock.when(request().withMethod("GET").withPath("/dmz/analytics/company/me/jobs"))
        .respond(response().withStatusCode(200)
            .withContentType(MediaType.APPLICATION_JSON)
            .withBody(COMPANY_JOBS_BODY));

    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/company/me/jobs", null);

    assertThat(response.statusCode(), is(200));
    JsonNode job = payloadOf(response).path("data").path("jobs").path(0);
    assertThat(job.path("applications").asInt(), is(6));
    assertThat(job.path("medianScore").asDouble(), is(66.0));
  }

  @Test
  void answers404ForAnAnalyticsRouteTheGatewayDoesNotName() throws Exception {
    HttpResponse<String> response =
        send("GET", CONTEXT_PATH + "/analytics/candidate/" + SPOOFED_USER_ID + "/benchmark", null);

    assertThat(response.statusCode(), is(404));
    lynqAnalyticsMock.verify(request(), VerificationTimes.exactly(0));
  }

  @Test
  void documentsTheRateLimitOnlyOnTheEndpointsThatReachLynqLlmOrLynqAgent() throws Exception {
    JsonNode paths = payloadOf(sendAnonymous("GET", CONTEXT_PATH + "/v3/api-docs", null))
        .path("paths");

    JsonNode turn = paths.path("/resume/tailor/{conversationId}/turn").path("post");
    assertThat(turn.path("responses").path("429").path("description").asText(),
        containsString("HEAVY quota: 10 requests per minute and 200 per day"));
    assertThat(turn.path("responses").path("429").path("headers").has("Retry-After"), is(true));
    assertThat(turn.path("responses").path("200").path("headers").has("X-RateLimit-Remaining"),
        is(true));
    assertThat(paths.path("/resume/{resumeId}/alias").path("put").path("responses").has("429"),
        is(false));
  }

  private static JsonNode payloadOf(HttpResponse<String> response) throws Exception {
    return JSON.readTree(response.body());
  }

  private static String dataField(HttpResponse<String> response, String field) throws Exception {
    return payloadOf(response).path("data").path(field).asText();
  }

  private String baseUrl() {
    return "http://localhost:" + port;
  }

  private void useRoles(String... roles) {
    accessToken =
        accessToken(JWT_SECRET, Instant.now().plus(15, ChronoUnit.MINUTES), List.of(roles));
  }

  /**
   * Sends without an Authorization header, the way the browser calls the auth routes that mint a
   * session: there is no token yet.
   */
  private HttpResponse<String> sendAnonymous(String method, String path, String body)
      throws Exception {
    HttpRequest.BodyPublisher publisher = body == null
        ? HttpRequest.BodyPublishers.noBody()
        : HttpRequest.BodyPublishers.ofString(body);

    HttpRequest.Builder builder = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + path))
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .method(method, publisher);

    if (body != null) {
      builder.header(CONTENT_TYPE_HEADER, APPLICATION_JSON);
    }

    return httpClient.send(builder.build(), HttpResponse.BodyHandlers.ofString());
  }

  private HttpResponse<String> send(String method, String path, String body) throws Exception {
    HttpRequest.BodyPublisher publisher = body == null
        ? HttpRequest.BodyPublishers.noBody()
        : HttpRequest.BodyPublishers.ofString(body);

    HttpRequest.Builder builder = HttpRequest.newBuilder()
        .uri(URI.create(baseUrl() + path))
        .header(AUTHORIZATION_HEADER, "Bearer " + accessToken)
        .header(REQUEST_UUID_HEADER, REQUEST_UUID)
        .method(method, publisher);

    if (body != null) {
      builder.header(CONTENT_TYPE_HEADER, APPLICATION_JSON);
    }

    return httpClient.send(builder.build(), HttpResponse.BodyHandlers.ofString());
  }
}
