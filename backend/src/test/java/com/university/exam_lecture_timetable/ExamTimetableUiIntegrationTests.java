package com.university.exam_lecture_timetable;

import java.time.LocalDate;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import org.springframework.test.web.servlet.MockMvc;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import org.springframework.transaction.support.TransactionTemplate;

import com.university.exam_lecture_timetable.dto.request.CreateSetupRequestDto;
import com.university.exam_lecture_timetable.dto.request.DraftRequest;
import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Preview;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Saved;
import com.university.exam_lecture_timetable.dto.response.SetupResponse;
import com.university.exam_lecture_timetable.entity.AppUserEntity;
import com.university.exam_lecture_timetable.entity.DepartmentEntity;
import com.university.exam_lecture_timetable.entity.ModuleEntity;
import com.university.exam_lecture_timetable.entity.SemesterEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupEntity;
import com.university.exam_lecture_timetable.entity.VenueEntity;
import com.university.exam_lecture_timetable.entity.VenueType;
import com.university.exam_lecture_timetable.service.AdminExamTimetableService;

import jakarta.persistence.EntityManager;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:exam_ui_test;MODE=PostgreSQL;DB_CLOSE_DELAY=-1",
    "spring.datasource.username=sa",
    "spring.datasource.password=",
    "spring.jpa.hibernate.ddl-auto=create-drop",
    "spring.flyway.enabled=false",
    "spring.sql.init.mode=never"
})
@AutoConfigureMockMvc
class ExamTimetableUiIntegrationTests {

    @Autowired
    MockMvc mvc;

    @Autowired
    JsonMapper json;

    @Autowired
    EntityManager em;

    @Autowired
    TransactionTemplate tx;

    @Autowired
    AdminExamTimetableService service;

    private static final String ADMIN = "ui-test-admin";

    @Test
    void timetableGenerationDisplayAndEditingWork()
            throws Exception {

        // Create isolated test data
        List<Long> ids = tx.execute(status -> createFixture());

        Long semesterId = ids.get(0);
        Long firstModule = ids.get(1);
        Long secondModule = ids.get(2);

        // Create exam period
        var request = new CreateSetupRequestDto(
                LocalDate.of(2026, 12, 18),
                "2025/2026",
                LocalDate.of(2026, 12, 22),
                "EXAM",
                List.of(semesterId),
                null
        );

        String setupResponse = mvc.perform(
                post("/api/admin/timetable-setup/setup")
                        .with(user(ADMIN).roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(json.writeValueAsString(request))
        )
                .andExpect(status().isCreated())
                .andReturn()
                .getResponse()
                .getContentAsString();

        long periodId = json.readValue(
                setupResponse,
                SetupResponse.class
        ).periodId();

        String api = "/api/admin/exam-timetables/" + periodId;

        // TC-TT-01: Retrieve timetable details
        mvc.perform(
                get(api).with(user(ADMIN).roles("ADMIN"))
        ).andExpect(status().isOk());

        // Enable two examinations
        enableExam(api, firstModule);
        enableExam(api, secondModule);

        // TC-TT-02: Generate timetable preview
        String previewBody = mvc.perform(
                post(api + "/preview")
                        .param("engine", "java")
                        .with(user(ADMIN).roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isOk())
                .andReturn()
                .getResponse()
                .getContentAsString();

        Preview preview = json.readValue(
                previewBody,
                Preview.class
        );

        assertTrue(preview.review().valid());
        assertEquals(2, preview.assignments().size());
        assertEquals(2, preview.review().exams().size());

        // TC-TT-03: Check venue allocation data
        for (var exam : preview.review().exams()) {

            assertEquals(120, exam.durationMinutes());
            assertFalse(exam.venues().isEmpty());

            for (var venue : exam.venues()) {
                assertNotNull(venue.venueId());
            }
        }

        var first = preview.assignments().getFirst();
        var second = preview.assignments().getLast();

        // TC-TT-04: Valid manual timeslot swap
        var swapped = List.of(
                new StartAssignment(
                        first.requirementId(),
                        second.startTimeslotId()
                ),
                new StartAssignment(
                        second.requirementId(),
                        first.startTimeslotId()
                )
        );

        assertTrue(
                service.review(periodId, swapped).valid()
        );

        // TC-TT-05 and 06: Invalid overlapping assignments
        var overlapping = List.of(
                first,
                new StartAssignment(
                        second.requirementId(),
                        first.startTimeslotId()
                )
        );

        var invalidReview = service.review(
                periodId,
                overlapping
        );

        assertFalse(invalidReview.valid());

        var invalidSave = service.save(
                periodId,
                overlapping,
                true,
                ADMIN
        );

        assertNull(invalidSave.timetableId());

        // TC-TT-07: Save a valid timetable draft
        String saveBody = json.writeValueAsString(
                new DraftRequest(swapped, true)
        );

        String savedResponse = mvc.perform(
                post(api + "/drafts")
                        .with(user(ADMIN).roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(saveBody)
        )
                .andExpect(status().isCreated())
                .andReturn()
                .getResponse()
                .getContentAsString();

        Saved saved = json.readValue(
                savedResponse,
                Saved.class
        );

        assertNotNull(saved.timetableId());
        assertEquals(1, saved.version());

        // TC-TT-08: Retrieve saved timetable
        var reopened = service.open(
                periodId,
                saved.timetableId()
        );

        assertNotNull(reopened);
        assertEquals(2, reopened.assignments().size());

        for (var expected : swapped) {

            assertTrue(
                    reopened.assignments().stream()
                            .anyMatch(actual
                                    -> actual.requirementId()
                                            .equals(expected.requirementId())
                                    && actual.startTimeslotId()
                                            .equals(expected.startTimeslotId())
                            )
            );
        }
    }

    // Enable an exam with a two-hour duration
    private void enableExam(String api, Long moduleId)
            throws Exception {

        mvc.perform(
                put(api + "/exams/" + moduleId)
                        .with(user(ADMIN).roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content("""
                                {
                                    "enabled": true,
                                    "durationMinutes": 120
                                }
                                """)
        ).andExpect(status().isNoContent());
    }

    // Create test data
    private List<Long> createFixture() {

        var admin = new AppUserEntity();

        admin.setUsername(ADMIN);
        admin.setEmail("ui-test@example.invalid");
        admin.setPasswordHash("unused-test-password");

        em.persist(admin);

        var department = new DepartmentEntity();

        department.setDepartmentName("UI Test Department");

        em.persist(department);

        var semester = new SemesterEntity();

        semester.setAcademicYear("2025/2026");
        semester.setSemesterName("1");
        semester.setStartingDate(
                LocalDate.of(2026, 12, 1)
        );

        em.persist(semester);

        // One hall with capacity for only one group
        var venue = new VenueEntity();

        venue.setVenueName("UI Test Hall");
        venue.setVenueType(VenueType.LECTURE_HALL);
        venue.setLectureCapacity(60);
        venue.setExamCapacity(40);
        venue.setPriority(1);
        venue.setIsAvailableForExams(true);

        em.persist(venue);

        long firstModule = createModule(
                "UIT101",
                department,
                semester
        );

        long secondModule = createModule(
                "UIT102",
                department,
                semester
        );

        em.flush();

        return List.of(
                semester.getSemesterId(),
                firstModule,
                secondModule
        );
    }

    // Create module and associated student group
    private long createModule(
            String code,
            DepartmentEntity department,
            SemesterEntity semester
    ) {

        var module = new ModuleEntity();

        module.setModuleCode(code);
        module.setModuleName(code);
        module.setCurriculum("C-23");
        module.setCredit(2);
        module.setDepartment(department);
        module.setSemester(semester);

        em.persist(module);

        var group = new StudentGroupEntity();

        group.setSemester(semester);
        group.setGroupSize(40);
        group.getModules().add(module);

        em.persist(group);

        return module.getModuleId();
    }
}
