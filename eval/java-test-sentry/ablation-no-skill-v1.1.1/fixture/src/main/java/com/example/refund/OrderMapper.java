package com.example.refund;

public interface OrderMapper {

    Order selectById(Long id);

    void updateStatus(Long id, String status);
}
