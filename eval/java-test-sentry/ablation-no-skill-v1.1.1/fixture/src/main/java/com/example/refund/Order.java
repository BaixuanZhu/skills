package com.example.refund;

import java.math.BigDecimal;

public class Order {

    private Long id;
    private Long userId;
    private String status;
    private BigDecimal paidAmount;

    public Order(Long id, Long userId, String status, BigDecimal paidAmount) {
        this.id = id;
        this.userId = userId;
        this.status = status;
        this.paidAmount = paidAmount;
    }

    public Long getId() {
        return id;
    }

    public Long getUserId() {
        return userId;
    }

    public String getStatus() {
        return status;
    }

    public BigDecimal getPaidAmount() {
        return paidAmount;
    }
}
