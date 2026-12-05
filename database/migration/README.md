# Database migrations

Flyway does not run in this project yet (Spring Boot 4 needs the `spring-boot-flyway` module, which is not in
`pom.xml`, and `flyway-mysql` does not support PostgreSQL). Tables are created by `ddl-auto=update`, which never
drops constraints or columns. So schema changes that `update` cannot do are SQL scripts here, **run by hand once,
in date order, before starting the backend version that needs them**:

```
psql -d <database> -f database/migration/<script>.sql
```

| Script | Needed by |
|---|---|
| `2026-12-05-timeslot-grid.sql` | Shared 06:00–21:00 time slot grid + holiday table. Without it the backend cannot save new slots (old NOT NULL on `timeslot.period_id`). |
