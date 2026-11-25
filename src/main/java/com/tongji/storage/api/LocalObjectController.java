package com.tongji.storage.api;

import com.tongji.auth.token.JwtService;
import com.tongji.knowpost.mapper.KnowPostMapper;
import com.tongji.knowpost.model.KnowPost;
import com.tongji.storage.LocalObjectStorage;
import jakarta.servlet.http.HttpServletRequest;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Profile;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;

@RestController
@Profile("knowhub")
@RequestMapping(LocalObjectStorage.API_PATH)
@RequiredArgsConstructor
public class LocalObjectController {
    private final LocalObjectStorage storage;
    private final KnowPostMapper posts;
    private final JwtService jwtService;

    @PutMapping("/posts/{postId}/{filename}")
    public ResponseEntity<Void> upload(@PathVariable long postId, @PathVariable String filename,
                                       HttpServletRequest request, @AuthenticationPrincipal Jwt jwt) throws IOException {
        KnowPost post = findPost(postId);
        if (!owns(post, jwt)) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN);
        }
        try (var stream = request.getInputStream()) {
            String etag = storage.put(LocalObjectStorage.postKey(postId, filename), request.getContentType(), stream);
            return ResponseEntity.noContent().eTag(etag).build();
        }
    }

    @GetMapping("/posts/{postId}/{filename}")
    public ResponseEntity<Resource> read(@PathVariable long postId, @PathVariable String filename,
                                         @AuthenticationPrincipal Jwt jwt) {
        KnowPost post = findPost(postId);
        boolean publicPost = "published".equals(post.getStatus()) && "public".equals(post.getVisible());
        if (!publicPost && !owns(post, jwt)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        return file(LocalObjectStorage.postKey(postId, filename));
    }

    @GetMapping("/avatars/{filename}")
    public ResponseEntity<Resource> avatar(@PathVariable String filename) {
        return file("avatars/" + filename);
    }

    private KnowPost findPost(long id) {
        KnowPost post = posts.findById(id);
        if (post == null || "deleted".equals(post.getStatus())) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        return post;
    }

    private boolean owns(KnowPost post, Jwt jwt) {
        return jwt != null && post.getCreatorId() != null && post.getCreatorId() == jwtService.extractUserId(jwt);
    }

    private ResponseEntity<Resource> file(String key) {
        Path path = storage.path(key);
        if (!Files.isRegularFile(path)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND);
        }
        MediaType type = MediaType.parseMediaType(LocalObjectStorage.contentType(key));
        if ("markdown".equals(type.getSubtype())) {
            type = MediaType.parseMediaType("text/plain; charset=UTF-8");
        }
        return ResponseEntity.ok().contentType(type).cacheControl(CacheControl.noStore())
                .body(new FileSystemResource(path));
    }
}
