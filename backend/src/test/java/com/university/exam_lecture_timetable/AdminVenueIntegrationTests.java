package com.university.exam_lecture_timetable;

import java.time.LocalDate;
import java.util.List;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.csrf;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import org.springframework.test.web.servlet.MockMvc;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.bind.annotation.ExceptionHandler;

import com.university.exam_lecture_timetable.dto.request.CreateSetupRequestDto;
import com.university.exam_lecture_timetable.dto.request.DraftRequest;
import com.university.exam_lecture_timetable.dto.request.StartAssignment;
import com.university.exam_lecture_timetable.dto.response.ExamTimetableResponses.Saved;
import com.university.exam_lecture_timetable.dto.response.SetupResponse;
import com.university.exam_lecture_timetable.entity.AppUserEntity;
import com.university.exam_lecture_timetable.entity.DepartmentEntity;
import com.university.exam_lecture_timetable.entity.ModuleEntity;
import com.university.exam_lecture_timetable.entity.SemesterEntity;
import com.university.exam_lecture_timetable.entity.StudentGroupEntity;
import com.university.exam_lecture_timetable.entity.TimetableEntity;
import com.university.exam_lecture_timetable.entity.TimetableStatus;
import com.university.exam_lecture_timetable.exception.ConflictException;

import jakarta.persistence.EntityManager;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:venue_integration_test;MODE=PostgreSQL;DB_CLOSE_DELAY=-1",
    "spring.datasource.username=sa",
    "spring.datasource.password=",
    "spring.jpa.hibernate.ddl-auto=create-drop",
    "spring.flyway.enabled=false",
    "timetable.slots.grid-job.enabled=false"
})
@AutoConfigureMockMvc
class AdminVenueIntegrationTests {

    @Autowired
    MockMvc mvc;

    @Autowired
    JsonMapper json;

    @Autowired
    EntityManager em;

    @Autowired
    TransactionTemplate tx;

    private static final String API = "/api/admin/venues";

    private String venueBody(String name, int capacity) {
        return """
            {
                "venueName": "%s",
                "venueType": "LECTURE_HALL",
                "lectureCapacity": %d,
                "examCapacity": 50,
                "priority": 1,
                "isAvailableForExams": true
            }
            """.formatted(name, capacity);
    }

    private long createVenue(String name) throws Exception {

        String response = mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody(name, 100))
        )
                .andExpect(status().isCreated())
                .andReturn()
                .getResponse()
                .getContentAsString();

        return json.readTree(response)
                .get("venueId").asLong();
    }

    // Test 1: Venue CRUD
    @Test
    void venueCrudWorks() throws Exception {

        long id = createVenue("Test Lecture Hall");

        mvc.perform(
                get(API)
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk());

        mvc.perform(
                get(API + "/" + id)
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.venueName")
                        .value("Test Lecture Hall"));

        mvc.perform(
                put(API + "/" + id)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody("Updated Hall", 150))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.venueName")
                        .value("Updated Hall"))
                .andExpect(jsonPath("$.lectureCapacity")
                        .value(150));

        mvc.perform(
                delete(API + "/" + id)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());

        mvc.perform(
                get(API + "/" + id)
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isNotFound());
    }

    // Test 2: Input validation
    @Test
    void invalidVenueIsRejected() throws Exception {

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody("", -10))
        )
                .andExpect(status().isBadRequest());
    }

// ATG-114: Additional venue validation tests
    @Test
    void blankVenueNameIsRejected() throws Exception {

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody("   ", 100))
        )
                .andExpect(status().isBadRequest());
    }

    @Test
    void negativeLectureCapacityIsRejected() throws Exception {

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody("Invalid Capacity Hall", -1))
        )
                .andExpect(status().isBadRequest());
    }

    @Test
    void negativeExamCapacityIsRejected() throws Exception {

        String body = venueBody("Invalid Exam Hall", 100)
                .replace("\"examCapacity\": 50",
                        "\"examCapacity\": -1");

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(body)
        )
                .andExpect(status().isBadRequest());
    }

    @Test
    void negativePriorityIsRejected() throws Exception {

        String body = venueBody("Invalid Priority Hall", 100)
                .replace("\"priority\": 1",
                        "\"priority\": -1");

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(body)
        )
                .andExpect(status().isBadRequest());
    }

    @Test
    void invalidVenueTypeIsRejected() throws Exception {

        String body = venueBody("Invalid Type Hall", 100)
                .replace("LECTURE_HALL", "INVALID_TYPE");

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(body)
        )
                .andExpect(status().isBadRequest());
    }

    @Test
    void oversizedVenueNameIsRejected() throws Exception {

        String name = "A".repeat(256);

        mvc.perform(
                post(API)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody(name, 100))
        )
                .andExpect(status().isBadRequest());
    }

    // Test 3: Admin authorization
    @Test
    void studentCannotCreateVenue() throws Exception {

        mvc.perform(
                post(API)
                        .with(user("student").roles("STUDENT"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(venueBody("Restricted Hall", 100))
        )
                .andExpect(status().isForbidden());
    }

    // Test 4: Venue availability
    @Test
    void blockAndUnblockTimeslot() throws Exception {

        long venueId = createVenue("Availability Test Hall");

        Long semesterId = tx.execute(status -> {

            SemesterEntity semester = new SemesterEntity();

            semester.setAcademicYear("2025/2026");
            semester.setSemesterName("1");
            semester.setStartingDate(
                    LocalDate.of(2026, 12, 1)
            );

            em.persist(semester);

            return semester.getSemesterId();
        });

        var request = new CreateSetupRequestDto(
                LocalDate.of(2026, 12, 18),
                "2025/2026",
                LocalDate.of(2026, 12, 18),
                "EXAM",
                List.of(semesterId),
                List.of()
        );

        mvc.perform(
                post("/api/admin/timetable-setup/setup")
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
                        .contentType("application/json")
                        .content(json.writeValueAsString(request))
        )
                .andExpect(status().isCreated());

        String slots = mvc.perform(
                get(API + "/timeslots")
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].timeslotId").exists())
                .andReturn()
                .getResponse()
                .getContentAsString();

        long slotId = json.readTree(slots)
                .get(0)
                .get("timeslotId")
                .asLong();

        String blocks = API + "/" + venueId + "/blocks";

        mvc.perform(
                put(blocks + "/" + slotId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());

        mvc.perform(
                get(blocks)
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0].timeslotId")
                        .value(slotId));

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isConflict());

        mvc.perform(
                delete(blocks + "/" + slotId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());

        mvc.perform(
                get(blocks)
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isEmpty());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// ATG-114: Additional availability integration tests
// TC-VA-01
    @Test
    void blockingUnknownTimeslotReturnsNotFound()
            throws Exception {

        long venueId = createVenue("Unknown Slot Test Hall");

        mvc.perform(
                put(API + "/" + venueId
                        + "/blocks/" + Long.MAX_VALUE)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNotFound());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// TC-VA-02
    @Test
    void blocksForUnknownVenueReturnsNotFound()
            throws Exception {

        mvc.perform(
                get(API + "/" + Long.MAX_VALUE + "/blocks")
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isNotFound());
    }

// TC-VA-03
    @Test
    void studentCannotBlockTimeslot()
            throws Exception {

        long venueId = createVenue("Restricted Block Hall");

        mvc.perform(
                put(API + "/" + venueId + "/blocks/1")
                        .with(user("student").roles("STUDENT"))
                        .with(csrf())
        )
                .andExpect(status().isForbidden());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// TC-VA-04
    @Test
    void studentCannotUnblockTimeslot()
            throws Exception {

        long venueId = createVenue("Restricted Unblock Hall");

        mvc.perform(
                delete(API + "/" + venueId + "/blocks/1")
                        .with(user("student").roles("STUDENT"))
                        .with(csrf())
        )
                .andExpect(status().isForbidden());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// TC-VA-05
    @Test
    void newVenueHasNoBlockedTimeslots()
            throws Exception {

        long venueId = createVenue("Empty Blocks Test Hall");

        mvc.perform(
                get(API + "/" + venueId + "/blocks")
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray())
                .andExpect(jsonPath("$").isEmpty());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// Test 5: Venue without bookings
    @Test
    void venueWithoutBookingsReturnsEmptyList() throws Exception {

        long venueId = createVenue("Booking Test Hall");

        mvc.perform(
                get(API + "/" + venueId + "/bookings")
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isArray())
                .andExpect(jsonPath("$").isEmpty());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }

// Test 6: Non-existing venue
    @Test
    void bookingsForUnknownVenueReturnsNotFound() throws Exception {

        mvc.perform(
                get(API + "/" + Long.MAX_VALUE + "/bookings")
                        .with(user("admin").roles("ADMIN"))
        )
                .andExpect(status().isNotFound());
    }

// Test 7: Booking API authorization
    @Test
    void studentCannotViewVenueBookings() throws Exception {

        long venueId = createVenue("Restricted Booking Hall");

        mvc.perform(
                get(API + "/" + venueId + "/bookings")
                        .with(user("student").roles("STUDENT"))
        )
                .andExpect(status().isForbidden());

        mvc.perform(
                delete(API + "/" + venueId)
                        .with(user("admin").roles("ADMIN"))
                        .with(csrf())
        )
                .andExpect(status().isNoContent());
    }
    // Test 8: Saved bookings and archived timetable filtering

    @Test
    void savedBookingsAreReturnedAndArchivedBookingsAreExcluded()
            throws Exception {

        long venueId = createVenue("Saved Booking Test Hall");

        // Create isolated academic test data
        List<Long> ids = tx.execute(status -> {

            var admin = new AppUserEntity();
            admin.setUsername("booking-test-admin");
            admin.setEmail("booking-test@example.invalid");
            admin.setPasswordHash("unused-in-this-test");
            em.persist(admin);

            var department = new DepartmentEntity();
            department.setDepartmentName("Booking Test Department");
            em.persist(department);

            var semester = new SemesterEntity();
            semester.setAcademicYear("2026/2027");
            semester.setSemesterName("1");
            semester.setStartingDate(LocalDate.of(2026, 12, 1));
            em.persist(semester);

            var module = new ModuleEntity();
            module.setModuleCode("BT1201");
            module.setModuleName("Booking Test Module");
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

            return List.of(
                    semester.getSemesterId(),
                    module.getModuleId()
            );
        });

        var admin = user("booking-test-admin").roles("ADMIN");

        // Create exam period
        var request = new CreateSetupRequestDto(
                LocalDate.of(2026, 12, 28),
                "2026/2027",
                LocalDate.of(2026, 12, 28),
                "EXAM",
                List.of(ids.get(0)),
                List.of()
        );

        String setupBody = mvc.perform(
                post("/api/admin/timetable-setup/setup")
                        .with(admin)
                        .with(csrf())
                        .contentType("application/json")
                        .content(json.writeValueAsString(request))
        )
                .andExpect(status().isCreated())
                .andReturn()
                .getResponse()
                .getContentAsString();

        long periodId = json.readValue(
                setupBody,
                SetupResponse.class
        ).periodId();

        String examApi = "/api/admin/exam-timetables/" + periodId;

        // Enable a two-hour exam
        mvc.perform(
                put(examApi + "/exams/" + ids.get(1))
                        .with(admin)
                        .with(csrf())
                        .contentType("application/json")
                        .content("""
                        {
                            "enabled": true,
                            "durationMinutes": 120
                        }
                        """)
        )
                .andExpect(status().isNoContent());

        // Generate timetable preview
        String previewBody = mvc.perform(
                post(examApi + "/preview?engine=java")
                        .with(admin)
                        .with(csrf())
        )
                .andExpect(status().isOk())
                .andReturn()
                .getResponse()
                .getContentAsString();

        var preview = json.readTree(previewBody);

        long requirementId = preview.get("assignments")
                .get(0)
                .get("requirementId")
                .asLong();

        long startTimeslotId = preview.get("assignments")
                .get(0)
                .get("startTimeslotId")
                .asLong();

        // Save the exam using our test venue
        var assignment = new StartAssignment(
                requirementId,
                startTimeslotId,
                List.of(venueId)
        );

        var draftRequest = new DraftRequest(
                List.of(assignment),
                true
        );

        String savedBody = mvc.perform(
                post(examApi + "/drafts")
                        .with(admin)
                        .with(csrf())
                        .contentType("application/json")
                        .content(json.writeValueAsString(draftRequest))
        )
                .andExpect(status().isCreated())
                .andReturn()
                .getResponse()
                .getContentAsString();

        var saved = json.readValue(savedBody, Saved.class);

        String bookingsApi = API + "/" + venueId + "/bookings";

        // Verify saved bookings and metadata
        mvc.perform(
                get(bookingsApi).with(admin)
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.length()").value(4))
                .andExpect(jsonPath("$[0].venueId").value(venueId))
                .andExpect(jsonPath("$[0].periodId").value(periodId))
                .andExpect(jsonPath("$[0].timetableId")
                        .value(saved.timetableId()))
                .andExpect(jsonPath("$[0].version").value(1))
                .andExpect(jsonPath("$[0].timetableStatus")
                        .value("DRAFT"))
                .andExpect(jsonPath("$[0].eventId").exists())
                .andExpect(jsonPath("$[0].timeslotId").exists())
                .andExpect(jsonPath("$[0].startTime").exists())
                .andExpect(jsonPath("$[0].endTime").exists());

        // Archive the saved timetable
        tx.executeWithoutResult(status -> {

            var timetable = em.find(
                    TimetableEntity.class,
                    saved.timetableId()
            );

            timetable.setStatus(TimetableStatus.ARCHIVED);
        });

        // Archived bookings must not be returned
        mvc.perform(
                get(bookingsApi).with(admin)
        )
                .andExpect(status().isOk())
                .andExpect(jsonPath("$").isEmpty());
    }

    @ExceptionHandler(ConflictException.class)
    public ResponseEntity<java.util.Map<String, Object>> handleVenueConflict(
            ConflictException ex) {

        return ResponseEntity.status(HttpStatus.CONFLICT)
                .body(java.util.Map.of(
                        "status", 409,
                        "error", "Conflict",
                        "message", ex.getMessage()
                ));
    }
}
