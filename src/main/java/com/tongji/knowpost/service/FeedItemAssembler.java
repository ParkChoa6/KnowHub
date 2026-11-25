package com.tongji.knowpost.service;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.tongji.counter.service.CounterService;
import com.tongji.knowpost.api.dto.FeedItemResponse;
import com.tongji.knowpost.model.KnowPostFeedRow;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Map;

@Component
@RequiredArgsConstructor
public class FeedItemAssembler {
    private final ObjectMapper objectMapper;
    private final CounterService counters;

    public List<FeedItemResponse> assemble(List<KnowPostFeedRow> rows, Long userId, boolean includeTop) {
        return rows.stream().map(row -> {
            String id = row.getId().toString();
            List<String> images = parseArray(row.getImgUrls());
            Map<String, Long> counts = counters.getCounts("knowpost", id, List.of("like", "fav"));
            return new FeedItemResponse(id, row.getTitle(), row.getDescription(),
                    images.isEmpty() ? null : images.getFirst(), parseArray(row.getTags()), row.getAuthorAvatar(),
                    row.getAuthorNickname(), row.getAuthorTagJson(), counts.getOrDefault("like", 0L),
                    counts.getOrDefault("fav", 0L), userId != null && counters.isLiked("knowpost", id, userId),
                    userId != null && counters.isFaved("knowpost", id, userId), includeTop ? row.getIsTop() : null);
        }).toList();
    }

    private List<String> parseArray(String json) {
        if (json == null || json.isBlank()) {
            return List.of();
        }
        try {
            List<String> items = objectMapper.readValue(json, new TypeReference<>() {});
            return items == null ? List.of() : items;
        } catch (JsonProcessingException exception) {
            return List.of();
        }
    }
}
