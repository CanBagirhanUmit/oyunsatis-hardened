<?php
/* The only database connection. Every query goes through a prepared statement. */
declare(strict_types=1);

const DB_DUPLICATE_KEY = 1062;
const DB_DEADLOCK = 1213;
const DB_TRANSACTION_ATTEMPTS = 5;

function db(): mysqli
{
    static $connection = null;
    if ($connection === null) {
        mysqli_report(MYSQLI_REPORT_ERROR | MYSQLI_REPORT_STRICT);
        $connection = new mysqli(
            require_env('DB_HOST'),
            require_env('DB_USER'),
            require_env('DB_PASSWORD'),
            require_env('DB_NAME')
        );
        $connection->set_charset('utf8mb4');
    }
    return $connection;
}

function require_env(string $name): string
{
    $value = getenv($name);
    if ($value === false || $value === '') {
        throw new RuntimeException("Environment variable $name is not set");
    }
    return $value;
}

/** Runs a SELECT and returns all rows. */
function db_all(string $sql, array $params = []): array
{
    return db()->execute_query($sql, $params)->fetch_all(MYSQLI_ASSOC);
}

/** Runs a SELECT and returns the first row, or null. */
function db_row(string $sql, array $params = []): ?array
{
    return db_all($sql, $params)[0] ?? null;
}

/** Runs an INSERT, UPDATE or DELETE and returns the number of affected rows. */
function db_run(string $sql, array $params = []): int
{
    $statement = db()->prepare($sql);
    $statement->execute($params);
    return (int) $statement->affected_rows;
}

/**
 * Runs $work in a transaction and rolls back if it throws. When the database picks
 * it as the victim of a deadlock, it starts over, so $work must only use the database.
 */
function db_transaction(callable $work): mixed
{
    for ($attempt = 1; ; $attempt++) {
        db()->begin_transaction();
        try {
            $result = $work();
            db()->commit();
            return $result;
        } catch (Throwable $e) {
            db()->rollback();
            if (!$e instanceof mysqli_sql_exception || $e->getCode() !== DB_DEADLOCK || $attempt === DB_TRANSACTION_ATTEMPTS) {
                throw $e;
            }
        }
    }
}
