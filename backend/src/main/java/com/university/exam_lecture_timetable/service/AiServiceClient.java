package com.university.exam_lecture_timetable.service;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.dto.solver.SolverOutput;
import com.university.exam_lecture_timetable.exception.GeminiProviderException;
import java.io.IOException;
import java.net.ConnectException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.net.http.HttpTimeoutException;
import java.time.Duration;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.json.JsonMapper;

/** Calls the FastAPI AI scheduling service (ai-service/). */
@Service
public class AiServiceClient {

    private static final Logger log = LoggerFactory.getLogger(AiServiceClient.class);
    private static final Duration HEALTH_TIMEOUT = Duration.ofSeconds(5);
    private static final Duration DEFAULT_GENERATE_TIMEOUT = Duration.ofMinutes(10);

    private final JsonMapper mapper;
    private final HttpClient http;
    private final URI baseUrl;
    private final Duration generateTimeout;

    @Autowired
    public AiServiceClient(JsonMapper mapper,
                           @Value("${timetable.ai-service.url:http://localhost:8000}") String baseUrl,
                           @Value("${timetable.ai-service.timeout:PT10M}") Duration generateTimeout) {
                // HTTP/1.1: Java's default HTTP/2 upgrade on plain http makes uvicorn reject POST requests with 400.
                this(mapper, HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1)
                        .connectTimeout(Duration.ofSeconds(5)).build(),
                URI.create(baseUrl.endsWith("/") ? baseUrl : baseUrl + "/"), generateTimeout);
    }

    AiServiceClient(JsonMapper mapper, HttpClient http, URI baseUrl) {
        this(mapper, http, baseUrl, DEFAULT_GENERATE_TIMEOUT);
    }

    AiServiceClient(JsonMapper mapper, HttpClient http, URI baseUrl, Duration generateTimeout) {
        this.mapper = mapper;
        this.http = http;
        this.baseUrl = baseUrl;
        this.generateTimeout = generateTimeout;
    }

    /** GET /health on the AI service. */
    public Health health() {
        var request = HttpRequest.newBuilder(baseUrl.resolve("health")).timeout(HEALTH_TIMEOUT).GET().build();
        return read(send(request), Health.class);
    }

    /**
     * POST /v1/exam-timetables/generate: runs the LangGraph workflow (solve, check, explain) on the AI service.
     * The output follows the solver contract; a solver status without a timetable is not an error here.
     */
    public GenerateResult generate(SolverInput input, String solver) {
        var body = Map.of("input", input, "options", Map.of("solver", solver, "explain", true));
        var request = HttpRequest.newBuilder(baseUrl.resolve("v1/exam-timetables/generate"))
                .timeout(generateTimeout)
                .header("Content-Type", "application/json")
                .POST(HttpRequest.BodyPublishers.ofString(mapper.writeValueAsString(body)))
                .build();
        var result = read(send(request), GenerateResult.class);
        if (result.output() == null || result.output().status() == null) {
            throw new GeminiProviderException(502, "AI_SERVICE_INVALID_RESPONSE",
                    "The AI scheduling service returned no solver output.");
        }
        return result;
    }

    private String send(HttpRequest request) {
        try {
            var response = http.send(request, HttpResponse.BodyHandlers.ofString());
            if (response.statusCode() == 422) {
                // The exam data does not match the solver contract; the details are for developers.
                log.warn("AI service rejected the request: {}", abbreviate(response.body()));
                throw new GeminiProviderException(502, "AI_SERVICE_REJECTED_INPUT",
                        "The AI scheduling service rejected the exam data. Check the exam setup and the server log.");
            }
            if (response.statusCode() != 200) {
                throw new GeminiProviderException(502, "AI_SERVICE_REQUEST_FAILED",
                        "The AI scheduling service returned HTTP " + response.statusCode() + ".");
            }
            return response.body();
        } catch (InterruptedException error) {
            Thread.currentThread().interrupt();
            throw new GeminiProviderException(503, "AI_SERVICE_UNAVAILABLE", "The AI service request was interrupted.");
        } catch (HttpTimeoutException error) {
            throw new GeminiProviderException(503, "AI_SERVICE_UNAVAILABLE",
                    "The AI scheduling service did not answer in time.", error);
        } catch (ConnectException error) {
            throw new GeminiProviderException(503, "AI_SERVICE_UNAVAILABLE",
                    "The AI scheduling service is not running at " + baseUrl + ".", error);
        } catch (IOException error) {
            throw new GeminiProviderException(503, "AI_SERVICE_UNAVAILABLE",
                    "The backend could not reach the AI scheduling service.", error);
        }
    }

    private <T> T read(String body, Class<T> type) {
        try {
            return mapper.readValue(body, type);
        } catch (JacksonException error) {
            throw new GeminiProviderException(502, "AI_SERVICE_INVALID_RESPONSE",
                    "The AI scheduling service returned invalid JSON.");
        }
    }

    private static String abbreviate(String text) {
        return text == null || text.length() <= 2000 ? text : text.substring(0, 2000) + "...";
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record GenerateResult(String solver, SolverOutput output, String explanation, List<String> steps) {}

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Health(String status, String solver, boolean geminiConfigured) {}
}