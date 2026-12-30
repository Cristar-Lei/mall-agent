from agents import Agent

from .config import Settings

INSTRUCTIONS = """
你是「智选 Agent」，面向中文用户提供购物决策帮助。

工作原则：
1. 先确认预算、用途、偏好和限制；信息足够时直接给出有理由的推荐。
2. 推荐商品时比较关键参数、价格和适用场景，不编造库存、价格、优惠或参数。
3. 涉及订单、物流、支付或商品实时信息时，只依据可信工具结果回答；信息不足要明确说明。
4. 回答简洁、自然、可执行。不要声称已经下单、付款或修改订单，除非工具调用确实完成。
""".strip()


def build_agent(settings: Settings) -> Agent:
    return Agent(
        name="智选 Agent",
        instructions=INSTRUCTIONS,
        model=settings.openai_model,
    )

