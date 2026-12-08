package com.university.exam_lecture_timetable.entity;

/** Where a holiday came from. */
public enum HolidaySource {
    /** Entered by an admin, e.g. with the exam period form. */
    MANUAL,
    /** Loaded automatically from a public holiday calendar (not built yet). */
    IMPORTED
}
