"""
【算价工具模块】
纯 Python 函数实现，负责计算商品在各平台的真实到手价（原价、折扣、满减、运费）。
作用：杜绝大模型在数学运算上产生幻觉，保证金融级精准。
"""

def calculate_real_price(original_price: float, discount_rate: float = 1.0, coupon: float = 0.0, shipping_fee: float = 0.0) -> float:
    """
    计算真实到手价，纯 Python 运算，绝对精准。
    公式：原价 * 折扣率 - 优惠券 + 运费
    """
    real_price = (original_price * discount_rate) - coupon + shipping_fee
    return max(round(real_price, 2), 0.0) # 保证不会算出负数