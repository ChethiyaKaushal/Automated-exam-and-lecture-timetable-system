package com.university.exam_lecture_timetable.config;

import org.springframework.context.annotation.Configuration;
import org.springframework.scheduling.annotation.EnableScheduling;

/**
 * Turns on @Scheduled jobs: the daily time slot grid job (TimeslotGridJob) and the token
 * blacklist cleanup (TokenBlacklistService.purgeExpiredTokens, which only removes expired
 * tokens from memory and never ran before this was added).
 */
@Configuration
@EnableScheduling
public class SchedulingConfig {
}
