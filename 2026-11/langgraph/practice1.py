import os
from typing import TypedDict
from dotenv import load_dotenv

from langchain.chat_models import init_chat_model
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langgraph.graph import StateGraph, START, END

load_dotenv()

# 답변 생성 및 검토에 사용할 gpt-5-mini 모델 인스턴스를 선언합니다.
model = init_chat_model(
    model_provider="openai",
    model="gpt-6-luna",
)

# 상태(State) 스키마 정의: 워크플로우 전반에서 유지되는 데이터 규격입니다.
class WorkflowState(TypedDict):
    question: str      # 사용자가 전달한 초기 입력 질문
    draft_content: str # 1단계 노드에서 생성한 기초 초안
    final_review: str  # 2단계 노드에서 교정된 최종 답변


# 1단계 노드 함수: 질문을 기반으로 기초 초안을 작성합니다.
def draft_generation_node(state: WorkflowState):
    print("-> [1단계] LLM 모델이 기초 초안을 작성합니다.")

    # 초안 작성을 위한 프롬프트 템플릿을 정의합니다.
    prompt = PromptTemplate.from_template(
        "당신은 리포트 작성 도우미 입니다. 다음 주제에 대해 핵심 내용을 2문장으로 간결하게 작성하세요.\n주제: {question}"
    )

    # 프롬프트, 모델, 파서를 파이프라인으로 연결합니다.
    chain = prompt | model | StrOutputParser()

    # 모델을 호출하여 초안을 생성합니다.
    draft = chain.invoke({"question": state["question"]})

    # 갱신할 상태 필드만 딕셔너리로 반환합니다.
    return {"draft_content": draft}

# 2단계 노드 함수: 작성된 초안을 검토하고 요약본으로 정제합니다.
def review_refinement_node(state: WorkflowState):
    print("-> [2단계] LLM 모델이 초안을 검토하고 최종본으로 정제합니다.")

    # 검토 및 정제를 위한 프롬프트 템플릿을 정의합니다.
    prompt = PromptTemplate.from_template(
        "당신은 리포트 검토 전문가입니다. 다음 초안의 어색한 문장을 다듬어 1줄 요약본으로 완성하세요.\n초안: {draft}"
    )
    # 체인을 구성합니다.
    chain = prompt | model | StrOutputParser()

    # 이전 노드에서 저장된 draft_content 상태값을 전달하여 호출합니다.
    review = chain.invoke({"draft": state["draft_content"]})

    # 갱신할 상태 필드를 반환합니다.
    return {"final_review": review}

# StateGraph 인스턴스를 생성하고 상태 스키마를 연결합니다.
builder = StateGraph(WorkflowState)

# 실행 단위인 노드를 그래프에 추가합니다.
builder.add_node("draft_node", draft_generation_node)
builder.add_node("review_node", review_refinement_node)

# 노드 간의 실행 순서를 엣지(Edge)로 지정합니다.
builder.add_edge(START, "draft_node")           # 시작 지점에서 draft_node로 이동
builder.add_edge("draft_node", "review_node")   # draft_node 종료 후 review_node로 이동
builder.add_edge("review_node", END)            # review_node 종료 후 파이프라인 종료

# 그래프 검증 및 실행 가능한 러너블 객체로 컴파일합니다.
app = builder.compile()

# 초기 입력을 전달하여 오케스트레이션을 실행합니다.
initial_input = {
    "question": "워크플로우 오케스트레이션과 단일 체인의 주요 차이점"
}

print("=== LLM 기반 오케스트레이션 파이프라인 실행 ===")
final_state = app.invoke(initial_input)

# 각 단계별로 갱신된 최종 상태 데이터를 출력합니다.
print("\n=== [최종 실행 결과] ===")
print(f"[질문]:\n{final_state['question']}\n")
print(f"[1단계 생성 초안]:\n{final_state['draft_content']}\n")
print(f"[2단계 최종 정제 결과]:\n{final_state['final_review']}")