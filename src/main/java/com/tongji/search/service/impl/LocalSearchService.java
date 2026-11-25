package com.tongji.search.service.impl;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.tongji.common.exception.BusinessException;
import com.tongji.common.exception.ErrorCode;
import com.tongji.knowpost.mapper.KnowPostMapper;
import com.tongji.knowpost.model.KnowPostFeedRow;
import com.tongji.knowpost.service.FeedItemAssembler;
import com.tongji.search.api.dto.SearchResponse;
import com.tongji.search.api.dto.SuggestResponse;
import com.tongji.search.service.SearchService;
import lombok.RequiredArgsConstructor;
import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Service;

import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Base64;
import java.util.List;

@Service
@Profile("knowhub")
@RequiredArgsConstructor
public class LocalSearchService implements SearchService {
    private final KnowPostMapper posts;
    private final FeedItemAssembler feedItems;
    private final ObjectMapper objectMapper;

    @Override
    public SearchResponse search(String q, int size, String tagsCsv, String after, Long userId) {
        int limit = Math.clamp(size, 1, 50);
        int offset = parseCursor(after);
        List<KnowPostFeedRow> rows = posts.searchPublic(keyword(q), tagsJson(tagsCsv), false, limit + 1, offset);
        boolean more = rows.size() > limit;
        List<KnowPostFeedRow> items = more ? rows.subList(0, limit) : rows;
        String next = more ? Base64.getUrlEncoder().withoutPadding()
                .encodeToString(Integer.toString(offset + limit).getBytes(StandardCharsets.US_ASCII)) : null;
        return new SearchResponse(feedItems.assemble(items, userId, false), next, more);
    }

    @Override
    public SuggestResponse suggest(String prefix, int size) {
        List<String> titles = posts.searchPublic(keyword(prefix), null, true, Math.clamp(size, 1, 20), 0)
                .stream().map(KnowPostFeedRow::getTitle).distinct().toList();
        return new SuggestResponse(titles);
    }

    private static String keyword(String value) {
        String keyword = value.trim();
        if (keyword.isEmpty() || keyword.length() > 120) {
            throw new BusinessException(ErrorCode.BAD_REQUEST, "请输入 1–120 字的搜索关键词");
        }
        return keyword;
    }

    private String tagsJson(String csv) {
        if (csv == null || csv.isBlank()) {
            return null;
        }
        List<String> tags = Arrays.stream(csv.split(",")).map(String::trim).filter(tag -> !tag.isEmpty()).limit(10).toList();
        if (tags.isEmpty()) {
            return null;
        }
        try {
            return objectMapper.writeValueAsString(tags);
        } catch (JsonProcessingException exception) {
            throw new IllegalStateException("Could not serialize search tags", exception);
        }
    }

    private static int parseCursor(String cursor) {
        if (cursor == null || cursor.isBlank()) {
            return 0;
        }
        try {
            int offset = Integer.parseInt(new String(Base64.getUrlDecoder().decode(cursor), StandardCharsets.US_ASCII));
            if (offset >= 0 && offset < 100_000) {
                return offset;
            }
        } catch (IllegalArgumentException ignored) {
            // Report malformed cursors as a normal invalid request.
        }
        throw new BusinessException(ErrorCode.BAD_REQUEST, "搜索分页游标无效");
    }
}
