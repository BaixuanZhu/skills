package com.example.refund;

public interface NotifyClient {

    void send(Long userId, String message);
}
