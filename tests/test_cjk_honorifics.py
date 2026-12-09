"""Japanese, Chinese and Korean names before an honorific suffix."""
import re

import pytest

from gateway.plugin_redaction import PublicRedactor
from server.ai_context import redact_contextually


@pytest.fixture(autouse=True)
def _data(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKFLOW_OBSERVER_DATA", str(tmp_path))


def _both(text):
    return redact_contextually(text), PublicRedactor(secret="k" * 32, principal="o|a", owner_names=[]).text(text)


@pytest.mark.parametrize("text,name,suffix", [
    ("山田太郎様からのメール", "山田太郎", "様"),
    ("田中さんとの打ち合わせ", "田中", "さん"),
    ("RE: 鈴木様 お見積り", "鈴木", "様"),
    ("スミスさんへ", "スミス", "さん"),
    ("王伟先生的邮件", "王伟", "先生"),
    ("李娜女士 会议", "李娜", "女士"),
    ("김민수님께 보고", "김민수", "님"),
    ("박지영 씨에게 답장", "박지영", "씨"),
])
def test_name_before_honorific_is_protected_and_suffix_kept(text, name, suffix):
    for out in _both(text):
        assert name not in out and suffix in out, out


@pytest.mark.parametrize("text", [
    "お客様各位", "皆さん、こんにちは", "お疲れ様です", "ご担当者様", "ユーザー様", "神様",
    "고객님 안내", "선생님께", "여러분 안녕하세요", "씨앗 구매",
])
def test_roles_and_groups_with_honorifics_stay_readable(text):
    for out in _both(text):
        assert out == text


def test_token_against_cjk_text_is_masked_once():
    for out in _both("RE: 山田様"):
        assert re.fullmatch(r"RE: PERSON_[0-9A-F]+様", out), out


@pytest.mark.parametrize("text,name", [
    ("发件人：张伟", "张伟"),
    ("收件人: 李娜", "李娜"),
    ("差出人: 山田 太郎", "山田"),
    ("宛先：鈴木一郎", "鈴木"),
    ("보낸 사람: 김민수", "김민수"),
    ("寄件者：陳小明", "陳小明"),
])
def test_names_after_cjk_mail_headers_are_protected(text, name):
    for out in _both(text):
        assert name not in out, out


@pytest.mark.parametrize("text", ["收件人：销售团队", "참조: 마케팅팀"])
def test_teams_after_cjk_mail_headers_stay_readable(text):
    for out in _both(text):
        assert out == text


@pytest.mark.parametrize("text,name,title", [
    ("佐藤部長 Re: 見積", "佐藤", "部長"),
    ("高橋課長への報告", "高橋", "課長"),
    ("王经理的邮件", "王", "经理"),
    ("请李老师审核", "李", "老师"),
    ("김부장님 회의", "김", "부장님"),
    ("박팀장님께", "박", "팀장님께"),
    ("박 과장에게", "박", "과장에게"),
])
def test_surname_before_job_title_is_protected_and_title_kept(text, name, title):
    for out in _both(text):
        assert name not in out.replace(title, "") and title in out, out


@pytest.mark.parametrize("text,leak", [("Zoom会議 - 高橋 健", "高橋"), ("中村 様", "中村")])
def test_spaced_japanese_names_are_protected(text, leak):
    for out in _both(text):
        assert leak not in out, out


@pytest.mark.parametrize("text", ["営業部長", "提高经理效率", "总经理办公室", "森の中", "마케팅팀님"])
def test_titles_without_a_surname_stay_readable(text):
    for out in _both(text):
        assert out == text
