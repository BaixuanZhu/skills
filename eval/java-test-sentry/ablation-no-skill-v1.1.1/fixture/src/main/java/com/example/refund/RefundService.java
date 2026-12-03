package com.example.refund;

import java.math.BigDecimal;
import java.time.LocalDateTime;

import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.stereotype.Service;

/**
 * 退款受理。业务规则见 refund() 内注释。
 */
@Service
public class RefundService {

    @Autowired
    private OrderMapper orderMapper;

    @Autowired
    private RefundMapper refundMapper;

    @Autowired
    private NotifyClient notifyClient;

    /**
     * 受理一笔退款。
     *
     * <p>规则：
     * <ol>
     *   <li>参数为空或金额非正 -> 拒绝</li>
     *   <li>订单不存在 -> 静默返回（幂等考虑，调用方不感知）</li>
     *   <li>订单状态不是 PAID -> 拒绝</li>
     *   <li>单笔退款超过支付金额 -> 拒绝</li>
     *   <li>累计退款超过支付金额 -> 拒绝</li>
     *   <li>非受理时段（22:00 ~ 次日 08:00）-> 拒绝</li>
     * </ol>
     */
    public void refund(Long orderId, BigDecimal amount) {
        if (orderId == null || amount == null || amount.compareTo(BigDecimal.ZERO) <= 0) {
            throw new BizException("参数不合法");
        }

        Order order = orderMapper.selectById(orderId);
        if (order == null) {
            return;
        }

        if (!"PAID".equals(order.getStatus())) {
            throw new BizException("订单状态不允许退款");
        }

        if (amount.compareTo(order.getPaidAmount()) > 0) {
            throw new BizException("退款金额超过支付金额");
        }

        BigDecimal refunded = refundMapper.sumAmountByOrderId(orderId);
        if (refunded.add(amount).compareTo(order.getPaidAmount()) > 0) {
            throw new BizException("累计退款超过支付金额");
        }

        int hour = LocalDateTime.now().getHour();
        if (hour >= 22 || hour < 8) {
            throw new BizException("非受理时段");
        }

        refundMapper.insert(orderId, amount);
        orderMapper.updateStatus(orderId, "REFUNDED");
        notifyClient.send(order.getUserId(), "退款成功");
    }
}
