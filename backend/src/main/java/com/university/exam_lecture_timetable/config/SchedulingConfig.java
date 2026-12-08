package com.university.exam_lecture_timetable.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Enables scheduled jobs for generating daily timeslots
 * and removing expired tokens from the blacklist.
 */

@Configuration
@EnableScheduling
public class SchedulingConfig {
}
