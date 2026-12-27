<?php
/* Image uploads. All upload forms go through store_uploaded_image(). */
declare(strict_types=1);

const UPLOAD_MAX_BYTES = 4 * 1024 * 1024;
const UPLOAD_MAX_PIXELS_PER_SIDE = 6000;

// Detected type => stored extension, and the extensions accepted from the client.
const UPLOAD_TYPES = [
    'image/jpeg' => ['jpg', 'jpeg'],
    'image/png' => ['png'],
    'image/gif' => ['gif'],
    'image/webp' => ['webp'],
];

/**
 * Validates $_FILES[$field] and stores it in $directory ('uploads' or
 * 'useruploads') under a random name. Returns that name, or null if no file was
 * sent. The client's file name is never used for storage.
 */
function store_uploaded_image(string $field, string $directory): ?string
{
    $file = $_FILES[$field] ?? null;
    if ($file === null || $file['error'] === UPLOAD_ERR_NO_FILE) {
        return null;
    }
    if (is_array($file['error'])) {
        throw new UserError(t('error.invalid_request'));
    }
    if (in_array($file['error'], [UPLOAD_ERR_INI_SIZE, UPLOAD_ERR_FORM_SIZE], true) || $file['size'] > UPLOAD_MAX_BYTES) {
        throw new UserError(t('upload.too_large'));
    }
    if ($file['error'] !== UPLOAD_ERR_OK || !is_uploaded_file($file['tmp_name'])) {
        throw new UserError(t('upload.failed'));
    }

    $mime = (new finfo(FILEINFO_MIME_TYPE))->file($file['tmp_name']);
    $extensions = UPLOAD_TYPES[$mime] ?? null;
    $clientExtension = strtolower(pathinfo($file['name'], PATHINFO_EXTENSION));
    $image = @getimagesize($file['tmp_name']);
    if ($extensions === null || !in_array($clientExtension, $extensions, true)
        || $image === false || $image['mime'] !== $mime) {
        throw new UserError(t('upload.bad_type'));
    }
    if (max($image[0], $image[1]) > UPLOAD_MAX_PIXELS_PER_SIDE) {
        throw new UserError(t('upload.bad_dimensions'));
    }

    $name = bin2hex(random_bytes(16)) . '.' . $extensions[0];
    $target = upload_path($directory, $name);
    if (file_exists($target) || !move_uploaded_file($file['tmp_name'], $target)) {
        throw new RuntimeException("Could not store upload in $directory");
    }
    chmod($target, 0644);
    return $name;
}

/** Removes a file this module stored. Images shipped with the site are kept. */
function delete_uploaded_image(string $directory, ?string $name): void
{
    if ($name !== null && preg_match('/^[0-9a-f]{32}\.(jpg|png|gif|webp)$/D', $name)) {
        @unlink(upload_path($directory, $name));
    }
}

/**
 * Stores an optional new image and passes its name (or the current one) to
 * $save. Whichever of the two files ends up unused is removed.
 */
function replace_image(string $field, string $directory, string $currentName, callable $save): void
{
    $newName = store_uploaded_image($field, $directory);
    try {
        $save($newName ?? $currentName);
    } catch (Throwable $e) {
        delete_uploaded_image($directory, $newName);
        throw $e;
    }
    if ($newName !== null) {
        delete_uploaded_image($directory, $currentName);
    }
}

function upload_path(string $directory, string $name): string
{
    return dirname(__DIR__) . "/$directory/$name";
}

/** URL of a stored image, already safe to print inside an attribute. */
function image_url(string $directory, string $name): string
{
    return $name === '' ? 'photos/profile.png' : e($directory . '/' . rawurlencode(basename($name)));
}
