from pydantic import BaseModel, Field


class AnnouncementCheck(BaseModel):
    is_ta_or_proctor_recruitment: bool = Field(
        ...,
        description="공지사항이 조교(TA, 교육조교, 연구조교 등)나 시험 감독관을 모집하는 내용이면 True, 아니면 False"
    )
    is_scholarship: bool = Field(
        ...,
        description="공지사항이 장학금에 관한 내용(장학생 모집·선발, 장학금 신청 안내 등)이면 True, 아니면 False"
    )
    reasoning: str = Field(
        ...,
        description="위의 True/False 판단을 내린 근거를 한국어로 한 문장으로 요약"
    )
