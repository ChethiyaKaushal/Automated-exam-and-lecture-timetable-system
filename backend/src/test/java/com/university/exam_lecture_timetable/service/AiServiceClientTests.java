package com.university.exam_lecture_timetable.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.sun.net.httpserver.HttpServer;
import com.university.exam_lecture_timetable.dto.solver.SolverInput;
import com.university.exam_lecture_timetable.exception.GeminiProviderException;
import java.net.InetSocketAddress;
import java.net.URI;
import java.net.http.HttpClient;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import tools.jackson.databind.json.JsonMapper;

class AiServiceClientTests {

    private HttpServer server;
    private int responseStatus;
    private String responseBody;
    private final AtomicReference<String> requestBody = new AtomicReference<>();

    @BeforeEach
    void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/health", exchange -> {
            byte[] bytes = responseBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(responseStatus, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.createContext("/v1/exam-timetables/generate", exchange -> {
            requestBody.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            byte[] bytes = responseBody.getBytes(StandardCharsets.UTF_8);
            exchange.getResponseHeaders().add("Content-Type", "application/json");
            exchange.sendResponseHeaders(responseStatus, bytes.length);
            exchange.getResponseBody().write(bytes);
            exchange.close();
        });
        server.start();
    }

    @AfterEach
    void stop() {
        server.stop(0);
    }

    private URI base() {
        return URI.create("http://127.0.0.1:" + server.getAddress().getPort() + "/");
    }

    private AiServiceClient client(URI base) {
        return new AiServiceClient(JsonMapper.builder().build(), HttpClient.newHttpClient(), base);
    }

    @Test
    void readsTheServiceHealth() {
        responseStatus = 200;
        responseBody = "{\"status\":\"UP\",\"solver\":\"not-ready\",\"geminiConfigured\":false,\"extra\":1}";

        var health = client(base()).health();

        assertThat(health).isEqualTo(new AiServiceClient.Health("UP", "not-ready", false));
    }

    @Test
    void errorStatusBecomes502() {
        responseStatus = 500;
        responseBody = "{}";
        assertThatThrownBy(() -> client(base()).health())
                .isInstanceOfSatisfying(GeminiProviderException.class, error -> {
                    assertThat(error.httpStatus()).isEqualTo(502);
                    assertThat(error.code()).isEqualTo("AI_SERVICE_REQUEST_FAILED");
                });
    }

    @Test
    void invalidJsonBecomes502() {
        responseStatus = 200;
        responseBody = "not json";
        assertThatThrownBy(() -> client(base()).health())
                .isInstanceOfSatisfying(GeminiProviderException.class,
                        error -> assertThat(error.code()).isEqualTo("AI_SERVICE_INVALID_RESPONSE"));
    }

    @Test
    void stoppedServiceBecomes503() {
        URI unused = base();
        server.stop(0);
        assertThatThrownBy(() -> client(unused).health())
                .isInstanceOfSatisfying(GeminiProviderException.class, error -> {
                    assertThat(error.httpStatus()).isEqualTo(503);
                    assertThat(error.code()).isEqualTo("AI_SERVICE_UNAVAILABLE");
                });
    }

    // ---------- generate ----------

    private static SolverInput input() {
        return new SolverInput(7L, List.of(), List.of(), List.of(), List.of(), List.of(), List.of());
    }

    @Test
    void generateSendsTheInputAndSolverAndReadsTheResult() {
        responseStatus = 200;
        responseBody = """
                {"solver":"cp-sat","explanation":"All 1 exams were scheduled over 1 days without clashes.",
                 "steps":["check_input: ...","solve: OPTIMAL in 0.1 s."],
                 "output":{"status":"OPTIMAL","periodId":7,"unscheduled":[],"diagnostics":[],
                   "stats":{"solveTimeSeconds":0.1,"timeLimitSeconds":60.0},
                   "assignments":[{"requirementId":101,"part":1,"studentCount":40,"date":"2026-12-01",
                     "startTime":"09:00:00","endTime":"12:00:00","startTimeslotId":1,"timeslotIds":[1,2,3,4,5,6],
                     "venues":[{"venueId":2,"allocatedCount":40,"groups":[{"groupId":11,"allocatedCount":40}]}]}]}}
                """;

        var result = client(base()).generate(input(), "cp-sat");

        assertThat(result.solver()).isEqualTo("cp-sat");
        assertThat(result.output().status()).isEqualTo("OPTIMAL");
        assertThat(result.output().assignments()).hasSize(1);
        assertThat(result.output().assignments().getFirst().venues().getFirst().venueId()).isEqualTo(2L);
        assertThat(result.explanation()).startsWith("All 1 exams");
        assertThat(result.steps()).hasSize(2);
        var sent = JsonMapper.builder().build().readTree(requestBody.get());
        assertThat(sent.path("input").path("periodId").asLong()).isEqualTo(7L);
        assertThat(sent.path("options").path("solver").asText()).isEqualTo("cp-sat");
        assertThat(sent.path("options").path("explain").asBoolean()).isTrue();
    }

    @Test
    void solverStatusWithoutTimetableIsNotAnError() {
        responseStatus = 200;
        responseBody = """
                {"solver":"gurobi","explanation":"No timetable can satisfy every rule.","steps":[],
                 "output":{"status":"INFEASIBLE","periodId":7,"assignments":[],"unscheduled":[],
                   "diagnostics":[{"code":"NOT_ENOUGH_DAYS","source":"PRECHECK","message":"Add days.","requirementIds":[]}],
                   "stats":{"solveTimeSeconds":0.0,"timeLimitSeconds":60.0}}}
                """;

        var result = client(base()).generate(input(), "gurobi");

        assertThat(result.output().hasTimetable()).isFalse();
        assertThat(result.output().diagnostics().getFirst().code()).isEqualTo("NOT_ENOUGH_DAYS");
    }

    @Test
    void rejectedExamDataBecomesAReadable502() {
        responseStatus = 422;
        responseBody = "{\"detail\":[{\"msg\":\"Exam 1: groups have 10 students but studentCount is 11.\"}]}";

        assertThatThrownBy(() -> client(base()).generate(input(), "gurobi"))
                .isInstanceOfSatisfying(GeminiProviderException.class, error -> {
                    assertThat(error.httpStatus()).isEqualTo(502);
                    assertThat(error.code()).isEqualTo("AI_SERVICE_REJECTED_INPUT");
                });
    }

    @Test
    void responseWithoutOutputBecomes502() {
        responseStatus = 200;
        responseBody = "{\"solver\":\"gurobi\"}";

        assertThatThrownBy(() -> client(base()).generate(input(), "gurobi"))
                .isInstanceOfSatisfying(GeminiProviderException.class,
                        error -> assertThat(error.code()).isEqualTo("AI_SERVICE_INVALID_RESPONSE"));
    }
}