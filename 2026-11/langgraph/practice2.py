import os
from typing import TypedDict
from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.prompts import PromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langgraph.graph import StateGraph, START, END

load_dotenv()

model = init_chat_model(
    model_provider="openai",
    model="gpt-6-luna",
)

# --------------- 중앙 공유 상태 스키마 정의
# TypedDict 활용
# -> 노드들이 주고받을 데이터의 이름(key)와 자료형(Type) 명시
# -> 데이터 무결성: 정의되지 않은 임의의 데이터 들어오는 것 방지
class PipelineState(TypedDict):
    topic: str # 사용자 질의
    extracted_keywords: str # 1단계 노드
    detailed_concept: str # 2단계 노드

# 노드: state를 입력받아 처리한 뒤
# 변경된 값만 반환하는 작업 함수
# 각 노드당 하나의 역할만 함 - 단일 책임

# --------------- 1단계 노드 -> 질의를 받아 핵심 키워드를 추출함
def keyword_extraction_node(state: PipelineState):
    print("-> [1단계] LLM 모델이 핵심 키워드를 추출합니다.")

    prompt = PromptTemplate.from_template(
        "당신은 개념 분석가입니다. " \
        "다음 주제의 핵심 키워드 3개를 쉼표로 구분하여 작성하세요." \
        "\n주제: {topic}"
    )

    # 단일 체인 연결 : 프롬프트, 모델, 파서
    chain = prompt | model | StrOutputParser()

    # 현재 state에 담긴 topic 값을 전달하여 모델을 호출힘
    keywords = chain.invoke({"topic": state["topic"]})

    # 갱신할 필드(extracted_keywords)만 딕셔너리 형태로 반환
    return {"extracted_keywords": keywords}

# --------------- 2단계 노드 -> 추출된 키워드를 상세 설명으로 확장함
# 이전 결과 참조: 1단계 노드가 State에 채워 넣은 extracted_keywords를 가져옴
# 2단계에서 최종 설명 도출
def concept_expansion_node(state: PipelineState):
    print("-> [2단계] LLM 모델이 키워드를 바탕으로 상세 설명을 작성합니다.")

    # 상세 설명 작성을 위한 프롬프트 템플릿
    prompt = PromptTemplate.from_template(
        "당신은 교육 전문가입니다. 제시된 키워드를 바탕으로 개념을 2문장 이내로 명확하게 설명하세요." \
        "\n키워드: {keywords}"
    )

    chain = prompt | model | StrOutputParser()

    # 1단계 노드가 갱신한 state의 extracted_keywords 호출
    explanation = chain.invoke({"keywords": state["extracted_keywords"]})

    # 최종 결과 필드 detailed_concept 반환
    return {"detailed_concept": explanation}


# --------------- 엣지 연결 : 노드와 엣지 엮기
# StateGraph 인스턴스 초기화 -> 위에서 정의한 PipelineState 스키마로 뼈대 생성
# StateGraph는 스키마를 기준으로 node + edge 등록해서 그래프 조립하는 도구임
# 다 조합한 뒤 compile()해야 실행 가능한 객체가 된다.
builder = StateGraph(PipelineState)

# 앞서 정의한 함수들을 실행단위 노드에 추가
builder.add_node("keyword_node", keyword_extraction_node)
builder.add_node("expansion_node", concept_expansion_node)

# 작업 순서를 엣지로 연결
builder.add_edge(START, "keyword_node") # 시작점 -> 1단계 노드
builder.add_edge("keyword_node", "expansion_node") # 1단계 종료 -> 2단계 노드
builder.add_edge("expansion_node", END) # 2단계 종료 -> 파이프라인 완료   

# --------------- 파이프라인 조립 및 실행: Graph Compile & invoke
app = builder.compile()

initial_input = {
    "topic": "LangGraph의 상태 머신 아키텍쳐",
}

print("=== [LangGraph 파이프라인 가동] ===")
final_state = app.invoke(initial_input)

print("\n=== [최종 실행 결과] ===")
print(f"[1. 입력 주제]: \n{final_state['topic']}\n")
print(f"[2. 추출된 핵심 키워드]: \n{final_state['extracted_keywords']}\n")
print(f"[3. 완성된 상세 개념 설명]: \n{final_state['detailed_concept']}")