package com.tongji.knowpost.service;

import org.springframework.data.redis.core.StringRedisTemplate;

public final class FeedCacheVersion {
    public static final String PUBLIC_KEY = "feed:version:public";

    private FeedCacheVersion() {
    }

    public static String mineKey(long userId) {
        return "feed:version:mine:" + userId;
    }

    public static String current(StringRedisTemplate redis, String key) {
        String value = redis.opsForValue().get(key);
        return value == null ? "0" : value;
    }
}
