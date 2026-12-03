package com.example.refund;

import java.math.BigDecimal;

public interface RefundMapper {

    /** 该订单已退金额合计。无退款记录时返回 0，不返回 null。 */
    BigDecimal sumAmountByOrderId(Long orderId);

    void insert(Long orderId, BigDecimal amount);
}
