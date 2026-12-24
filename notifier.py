import logging
import os
import smtplib

from anthropic import transform_schema
from todoist_api_python.api import TodoistAPI
from true_email import true_email
from true_line import true_line

import batch
from config import OPUS_MODEL, get_anthropic_client
from models import AnnouncementCheck

logger = logging.getLogger('snuphya')

# Opus 5.5 always thinks, and thinking counts toward max_tokens
URGENCY_MAX_TOKENS = 8000


def send_announcement_email(subject, body, announcement):
    image_code = None
    if 'image_code' in announcement and announcement['image_code']:
        image_code = announcement['image_code'][0]
    files = announcement.get('file', [])
    try:
        true_email.self_email(subject, body, image_code, files)
    except smtplib.SMTPSenderRefused:
        true_email.self_email(subject, f'{body}\n첨부파일 건너뜀')


def make_email_subject(announcement, include_header=True):
    link = announcement['link']
    title = announcement['title']
    if 'id=undergraduate' in link:
        return f'{"[물천인트라넷]" if include_header else ""}[학부] {title}'
    elif 'id=graduate' in link:
        return f'{"[물천인트라넷] " if include_header else ""}{title}'
    else:
        return f'{"[물천인트라넷]" if include_header else ""}[?] {title}'


def related_to_grad_school(announcement):
    link = announcement['link']
    if 'id=graduate' in link:
        return True
    body = f'{announcement["title"]}\n{announcement["body"]}'
    return any(keyword in body for keyword in ['대학원', '대학(원)', '석사', '박사', '석박'])


def format_announcement_body(announcement, summary=None):
    if summary:
        body = f'{summary}\n\n{announcement["body"]}\n\n'
    else:
        body = f'요약 전체 실패\n\n\n{announcement["body"]}\n\n'
    body += (f'확인 시간: {announcement["check_time"]}\n'
             f'조회수: {announcement["view_count"]}\n')
    for each_file in announcement.get('file', []):
        body += f'{each_file["code"]}: {each_file["name"]}\n'
    return body


def analyze_announcement_if_urgent(announcement_subject, announcement_content):
    system_instruction = (
        "당신은 공지사항을 분석하는 행정 보조 AI입니다. "
        "주어진 제목과 내용을 바탕으로 다음 두 가지를 판단하여 구조화된 데이터로 반환하세요.\n"
        "1. 조교 또는 감독관 모집 여부 (TA, 교육조교, 연구조교, 시험 감독관 모집 등)\n"
        "2. 장학금 관련 여부 (장학생 모집·선발, 장학금 신청 안내 등)"
    )
    user_input = (
        f"<제목>\n{announcement_subject}\n</제목>\n\n"
        f"<내용>\n{announcement_content}\n</내용>"
    )
    response = get_anthropic_client().beta.messages.create(
        model=OPUS_MODEL,
        max_tokens=URGENCY_MAX_TOKENS,
        system=system_instruction,
        messages=[{"role": "user", "content": user_input}],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": transform_schema(AnnouncementCheck)},
        },
        # a safety refusal reruns the request on a fallback model instead of failing the run
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        timeout=60.0,
    )
    # a refusal or max_tokens stop leaves partial JSON, so check before validating
    if response.stop_reason != 'end_turn':
        raise RuntimeError(f'urgency analysis did not finish: stop_reason={response.stop_reason}')
    result = AnnouncementCheck.model_validate_json(
        ''.join(block.text for block in response.content if block.type == 'text'))
    logger.info(f'{announcement_subject}\n분석 결과: {result}')
    return result


def add_todolist(name, description, due_date='today', priority=1):
    api_token = os.getenv('TODOIST_API_TOKEN')
    api = TodoistAPI(api_token)
    task = api.add_task(
        content=name,
        description=description,
        due_string=due_date,
        priority=priority,
        labels=['물천인트라넷']
    )
    logger.info(f"작업 생성 성공: {task.content} (ID: {task.id})")


def finalize_processing_batch(new_left_batch, get_batch_announcements):
    announcement_list = []
    for each_batch in new_left_batch:
        announcement_list.extend(get_batch_announcements(each_batch))
    subject = '[물천인트라넷] 요약 진행중'
    body = ''
    for a in announcement_list:
        body += (f'{a["title"]}\n\n'
                 f'조회수: {a["view_count"]}\n'
                 f'확인 시간: {a["check_time"]}\n'
                 f'링크: {a["link"]}\n\n\n')
    body += f'\n{"-" * 10}\n'
    for a in announcement_list:
        body += (f'제목: {a["title"]}\n\n'
                 f'본문:\n{a["body"]}\n\n\n')
    body = body.strip()
    true_email.self_email(subject, body)


def importance_label(analysis_result):
    # TA/proctor recruitment outranks scholarships; None means not an important announcement
    if analysis_result.is_ta_or_proctor_recruitment:
        return '조교/감독관 모집'
    if analysis_result.is_scholarship:
        return '장학금'
    return None


def check_if_urgent(announcement_list):
    if not announcement_list:
        logger.info('no to-be-checked announcement')
        return
    for announcement in announcement_list:
        if not related_to_grad_school(announcement):
            continue
        analysis_result = analyze_announcement_if_urgent(
            announcement['title'], announcement['body'])
        label = importance_label(analysis_result)
        if label is None:
            continue

        subject = '[물천인트라넷][중요] ' + announcement['title']
        analysis_text = f'분류: {label}\n판단 근거: {analysis_result.reasoning}'
        # handled announcements never reach the batch, so the summary is made here
        summary = batch.summarize_now(announcement)
        summary_and_analysis = f'{summary}\n\n{analysis_text}'
        body = (f'{summary}\n\n{announcement["body"]}\n\n\n'
                f'{analysis_text}\n\n'
                f'확인 시간: {announcement["check_time"]}\n'
                f'조회수: {announcement["view_count"]}\n'
                f'링크: {announcement["link"]}\n')
        for each_file in announcement.get('file', []):
            body += f'{each_file["code"]}: {each_file["name"]}\n'

        send_announcement_email(subject, body, announcement)

        if analysis_result.is_ta_or_proctor_recruitment:
            true_line.send_text(f'{subject}\n\n{summary_and_analysis}')
            add_todolist(announcement['title'], summary_and_analysis,
                         due_date='in 5 minutes', priority=4)
        else:
            add_todolist(announcement['title'], summary_and_analysis,
                         due_date='today', priority=2)

        yield announcement
