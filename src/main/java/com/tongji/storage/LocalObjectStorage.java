package com.tongji.storage;

import com.tongji.common.exception.BusinessException;
import com.tongji.common.exception.ErrorCode;
import com.tongji.storage.api.dto.StoragePresignResponse;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.HexFormat;
import java.util.Map;
import java.util.UUID;
import java.util.regex.Pattern;

@Service
@Profile("knowhub")
public class LocalObjectStorage {
    public static final String API_PATH = "/api/v1/storage/local";
    private static final String MARKDOWN = "text/markdown";
    private static final int MAX_MARKDOWN = 2 * 1024 * 1024;
    private static final int MAX_IMAGE = 10 * 1024 * 1024;
    private static final Map<String, String> IMAGE_EXTENSIONS = Map.of(
            "image/jpeg", "jpg", "image/png", "png", "image/webp", "webp", "image/gif", "gif");
    private static final Map<String, String> IMAGE_TYPES = Map.of(
            "jpg", "image/jpeg", "png", "image/png", "webp", "image/webp", "gif", "image/gif");
    private static final Pattern FILE_KEY = Pattern.compile(
            "posts/[1-9][0-9]*/(?:content[.]md|[a-f0-9]{32}[.](?:jpg|png|webp|gif))"
                    + "|avatars/[1-9][0-9]*-[a-f0-9]{32}[.](?:jpg|png|webp|gif)");
    private final Path root;

    public LocalObjectStorage(@Value("${knowhub.storage.directory}") String directory) {
        root = Path.of(directory).toAbsolutePath().normalize();
    }

    public StoragePresignResponse createUpload(long postId, String scene, String contentType) {
        String key = switch (scene) {
            case "knowpost_content" -> {
                if (!MARKDOWN.equals(contentType)) {
                    throw badRequest("正文需使用 Markdown 格式");
                }
                yield contentKey(postId);
            }
            case "knowpost_image" -> postKey(postId, imageName(contentType));
            default -> throw badRequest("不支持的上传场景");
        };
        // The local PUT endpoint uses the user's JWT and checks ownership on each request.
        return new StoragePresignResponse(key, url(key), Map.of("Content-Type", contentType), 0);
    }

    public String storeAvatar(long userId, String contentType, InputStream stream) throws IOException {
        String key = "avatars/" + userId + "-" + imageName(contentType);
        put(key, contentType, stream);
        return url(key);
    }

    public String put(String key, String contentType, InputStream stream) throws IOException {
        Path destination = path(key);
        String expectedType = contentType(key);
        String actualType = contentType == null ? "" : contentType.split(";", 2)[0].trim();
        if (!expectedType.equalsIgnoreCase(actualType)) {
            throw badRequest("上传类型与文件用途不匹配");
        }
        int limit = MARKDOWN.equals(expectedType) ? MAX_MARKDOWN : MAX_IMAGE;
        byte[] bytes = stream.readNBytes(limit + 1);
        if (bytes.length == 0 || bytes.length > limit) {
            throw badRequest("文件为空或超出大小限制");
        }
        Files.createDirectories(destination.getParent());
        Path staging = Files.createTempFile(destination.getParent(), "upload-", ".part");
        try {
            Files.write(staging, bytes);
            Files.move(staging, destination, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally {
            Files.deleteIfExists(staging);
        }
        return "\"" + sha256(bytes) + "\"";
    }

    public void verifyContent(long postId, String key, long size, String etag, String sha) throws IOException {
        if (!contentKey(postId).equals(key)) {
            throw badRequest("正文对象不属于当前知文");
        }
        Path file = path(key);
        if (!Files.isRegularFile(file) || Files.size(file) != size || size <= 0 || size > MAX_MARKDOWN) {
            throw badRequest("请先上传正文并检查文件大小");
        }
        String actualSha = sha256(Files.readAllBytes(file));
        if (!actualSha.equalsIgnoreCase(sha) || !("\"" + actualSha + "\"").equals(etag)) {
            throw badRequest("正文校验失败，请重新上传");
        }
    }

    public Path path(String key) {
        if (!FILE_KEY.matcher(key).matches()) {
            throw badRequest("文件路径无效");
        }
        return root.resolve(key);
    }

    public static String contentType(String key) {
        return key.endsWith(".md") ? MARKDOWN : IMAGE_TYPES.get(key.substring(key.lastIndexOf('.') + 1));
    }

    public static String postKey(long postId, String filename) {
        return "posts/" + postId + "/" + filename;
    }

    private static String contentKey(long postId) {
        return postKey(postId, "content.md");
    }

    private static String url(String key) {
        return API_PATH + "/" + key;
    }

    private static String imageName(String contentType) {
        String extension = IMAGE_EXTENSIONS.getOrDefault(contentType == null ? "" : contentType, "");
        if (extension.isEmpty()) {
            throw badRequest("图片支持 JPEG、PNG、WebP 和 GIF");
        }
        return UUID.randomUUID().toString().replace("-", "") + "." + extension;
    }

    private static String sha256(byte[] bytes) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 unavailable", exception);
        }
    }

    private static BusinessException badRequest(String message) {
        return new BusinessException(ErrorCode.BAD_REQUEST, message);
    }
}
