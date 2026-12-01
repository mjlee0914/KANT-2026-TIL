# [수정] 사용하지 않는 import os 제거
from dotenv import load_dotenv
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage
from langchain_core.tools import tool # 일반 파이썬 함수를 LangChain 도구 규격으로 변환하는 데코레이터
from typing import Annotated, TypedDict
# [수정] 같은 모듈(langgraph.prebuilt)에서 가져오는 import를 한 줄로 합침
from langgraph.prebuilt import ToolNode, tools_condition
# [수정] END는 직접 쓰지 않음 → tools_condition이 내부적으로 "tools" 또는 END로 분기해주기 때문
from langgraph.graph import StateGraph, START

# add_messages 리듀서: 질문, 도구 호출 요청, 도구 반환값, 최종 답변이 순차적으로 기록되도록 목록을 누적 관리
from langgraph.graph.message import add_messages

# .env 파일에 저장된 환경 변수를 로드합니다.
load_dotenv()

model = ChatOpenAI(
    model="gpt-6-luna",
    reasoning_effort="low"
)

# -------------- @tool 데코레이터를 활용한 계산 도구 정의
# @tool 데코레이터는 함수의 이름, 독스트링(설명), 타입 힌트를 도구 스키마로 변환
@tool
def calculate_beverage_price(unit_price: int, quantity: int, extra_charge: int = 0) -> int:
    """매장 주문 환경에서 음료 단가와 주문 수량, 추가 옵션 금액을 전달받아 총 결제 금액을 산출합니다.

    Args:
        unit_price: 음료 단가
        quantity: 구매 수량
        extra_charge: 추가 옵션 금액
    """

    # 단가와 수량을 곱한 값에 추가 옵션 금액을 더한 총합을 정수형으로 반환
    total = unit_price * quantity + extra_charge
    return int(total)

# 워크플로우에 연동할 도구들을 리스트 형태로 묶어 관리합니다.
tools = [calculate_beverage_price]

# 모델에 도구 목록을 전달하여 도구 호출이 가능한 전용 모델 체인을 생성합니다.
# [수정] 위에서 만든 tools 리스트를 재사용 → 도구를 추가할 때 한 곳(tools)만 고치면 모델과 ToolNode에 함께 반영됨
model_with_tools = model.bind_tools(tools)

# -------------- 대화 기록 누적을 위한 AgentState 설계
# 대화와 도구 실행 기록을 순서대로 누적 보관할 상태 스키마입니다.
class AgentState(TypedDict):
    # 새로운 메시지가 전달되면 기존 리스트 끝에 이어 붙입니다.
    messages: Annotated[list, add_messages]

# -------------- 챗봇 노드(Chatbot Node)와 ToolNode 선언
# 상태 일지를 전달받아 언어 모델을 호출하는 챗봇 노드 함수입니다.
def chatbot_node(state: AgentState):
    print("[챗봇 노드] 사용자의 입력을 분석하고 다음 행동을 결정합니다.")
    
    # 도구가 바인딩된 모델을 호출하여 결과를 메시지 상태에 반환합니다.
    response = model_with_tools.invoke(state["messages"])
    return {"messages": [response]}

# 정의한 도구 리스트를 전달하여 실제 함수 실행을 전담할 ToolNode를 생성합니다.
tool_node = ToolNode(tools=tools)


# -------------- tools_condition 기반 순환 워크플로우 연결
# 상태 스키마를 지정하여 워크플로우 빌더를 초기화합니다.
builder = StateGraph(AgentState)

# 노드 등록
builder.add_node("chatbot", chatbot_node)
builder.add_node("tools", tool_node)

# 시작(START) 지점에서 첫 번째 챗봇 노드로 연결합니다.
builder.add_edge(START, "chatbot")

# 챗봇의 판단에 따라 도구 실행 노드로 갈지 종료(END)할지 자동 분기합니다.
builder.add_conditional_edges("chatbot", tools_condition)

# 도구 실행 결과를 들고 다시 챗봇 노드로 복귀하는 순환 엣지를 연결합니다.
builder.add_edge("tools", "chatbot")

# 그래프 토폴로지 구조를 검증하고 실행 가능한 객체로 컴파일합니다.
app = builder.compile()
print("ToolNode 기반 자율 순환 파이프라인 컴파일 완료!")


# -------------- 파이프라인 실행 및 도구 호출 검증
# 사용자 질문: 연산이 필요한 구체적인 구매 조건을 전달합니다.
# 예시: user_query = "단가 4500원짜리 카페라떼 2잔을 사고 샷 추가 500원을 더하면 총 얼마인가요?"
user_query = input("질문 입력:")

# [수정] 기존 코드는 model_with_tools.invoke()로 모델을 직접 호출하고,
#        calculate_beverage_price.invoke()로 함수도 직접 실행해서 위에서 만든 그래프(app)를 전혀 거치지 않았음.
#        → 이제 app.invoke()로 그래프를 실행해 chatbot → tools → chatbot 순환을 그래프가 자동으로 처리하게 함.
#          (3단계 함수 실행은 ToolNode가, 4단계 결과 반환은 다시 호출된 chatbot 노드가 담당)
print("=== [그래프 실행 시작] ===")

# [수정] 그래프 입력은 문자열이 아니라 AgentState 모양의 딕셔너리여야 함.
#        ("user", 질문) 튜플은 add_messages 리듀서가 HumanMessage로 자동 변환해줌.
# [수정] system 메시지로 모델 전체의 행동 규칙을 지정 → 금액 계산을 머릿속으로 하지 않고 도구를 쓰도록 유도
#   1) 역할 이름: "system_message" → "system" (튜플의 첫 값은 정해진 역할 이름만 가능. 아니면 ValueError)
#   2) 내용: 빈 문자열("")이면 아무 규칙도 전달되지 않으므로 지시문을 채움
#   3) 쉼표: 튜플 사이에 쉼표가 없으면 ("a","b")("c","d")를 "튜플 호출"로 해석 → TypeError
#   ※ app.invoke() 입력에 넣었으므로 system 메시지도 state에 저장되어 pretty_print()에 "System Message"로 보임
system_prompt = (
    "당신은 매장 주문 금액을 안내하는 도우미입니다.\n"
    "- 금액 계산이 필요한 질문에는 절대 직접 계산하지 말고, 반드시 calculate_beverage_price 도구를 사용하세요.\n"
    "- 음료뿐 아니라 음식 등 모든 주문 금액 계산에 이 도구를 사용합니다.\n"
    "- 단가 없이 총액만 주어지면 그 총액을 unit_price로, quantity는 1로 넣으세요.\n"
    "- 서비스 차지, 배달비, 옵션 추가 금액 등 추가 비용은 extra_charge에 합산해서 넣으세요.\n"
    "- 도구 결과를 받은 뒤에는 그 결과를 바탕으로 최종 금액을 한국어로 안내하세요."
)

result = app.invoke({"messages": [
    ("system", system_prompt),
    ("user", user_query),
    ]})

# [수정] 결과도 AgentState 모양 → result["messages"]에 대화 전체 기록이 순서대로 쌓여 있음.
#        예상 순서: HumanMessage → AIMessage(tool_calls) → ToolMessage(9500) → AIMessage(최종 답변)
print("\n=== [누적된 메시지 기록] ===")
for message in result["messages"]:
    # pretty_print(): 메시지 종류(Human/Ai/Tool)와 내용, tool_calls 정보를 보기 좋게 출력
    message.pretty_print()

# [수정] 마지막 메시지가 도구 결과를 바탕으로 모델이 만든 최종 자연어 답변
print("\n=== [최종 답변] ===")
#print(type(result["messages"][-1].content)) # --> 를 아래로 예쁘게 정리함.
print(result["messages"][-1].content[0]['text'])