"""
Pytest tests for WordForm and /add_word/<topic_id> route.
Covers the fix for WTForms TypeError: Choices cannot be None.
"""

import pytest
from werkzeug.security import generate_password_hash
from werkzeug.datastructures import MultiDict

from app import create_app
from app.forms import WordForm
from app.models import db, User, Topic, Word, WordProgress
from config import Config


class AddWordTestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    WTF_CSRF_ENABLED = False
    SECRET_KEY = 'test-secret-key'


@pytest.fixture
def app_ctx():
    app = create_app(AddWordTestConfig)
    with app.app_context():
        db.create_all()
        user = User(
            username='vocab_tester',
            password_hash=generate_password_hash('password123')
        )
        db.session.add(user)
        db.session.commit()

        topic = Topic(name='Academic Vocabulary', user_id=user.id)
        db.session.add(topic)
        db.session.commit()

        yield app, user, topic

        db.session.remove()
        db.drop_all()


@pytest.fixture
def auth_client(app_ctx):
    app, user, topic = app_ctx
    client = app.test_client()
    resp = client.post('/login', data={
        'username': user.username,
        'password': 'password123'
    }, follow_redirects=False)
    assert resp.status_code in (200, 302)
    return client, user, topic


def test_get_add_word_page(auth_client):
    """1. GET trang thêm từ vựng."""
    client, _, topic = auth_client
    resp = client.get(f'/add_word/{topic.id}')
    assert resp.status_code == 200
    assert topic.name in resp.get_data(as_text=True)

    # Non-existent topic returns 404
    resp_404 = client.get('/add_word/999999')
    assert resp_404.status_code == 404


def test_post_add_word_valid(auth_client):
    """2 & 7. POST thêm từ vựng hợp lệ và kiểm tra lưu thành công trong database."""
    client, user, topic = auth_client
    resp = client.post(f'/add_word/{topic.id}', data={
        'term': 'resilient',
        'ipa': '/rɪˈzɪl.jənt/',
        'definition': 'kiên cường, có khả năng phục hồi nhanh',
        'example_sentence': 'She is resilient in the face of adversity.',
        'synonyms': 'strong, adaptable',
        'topic_id': str(topic.id),
    }, follow_redirects=False)

    assert resp.status_code == 302
    assert f'/add_word/{topic.id}' in resp.headers['Location']

    saved = Word.query.filter_by(term='resilient', topic_id=topic.id).first()
    assert saved is not None
    assert saved.ipa == '/rɪˈzɪl.jənt/'
    assert saved.definition == 'kiên cường, có khả năng phục hồi nhanh'
    assert saved.example_sentence == 'She is resilient in the face of adversity.'
    assert saved.synonyms == 'strong, adaptable'
    assert saved.user_id == user.id

    progress = WordProgress.query.filter_by(user_id=user.id, word_id=saved.id).first()
    assert progress is not None


def test_post_add_word_optional_fields_empty(auth_client):
    """3. POST khi các trường tùy chọn để trống."""
    client, user, topic = auth_client
    resp = client.post(f'/add_word/{topic.id}', data={
        'term': 'ubiquitous',
        'ipa': '',
        'definition': 'có mặt ở khắp mọi nơi',
        'example_sentence': '',
        'synonyms': '',
    }, follow_redirects=False)

    assert resp.status_code == 302

    saved = Word.query.filter_by(term='ubiquitous', topic_id=topic.id).first()
    assert saved is not None
    assert saved.ipa == ''
    assert saved.example_sentence == ''
    assert saved.synonyms == ''
    assert saved.user_id == user.id


def test_post_add_word_valid_select_field(auth_client):
    """4. POST với giá trị SelectField (topic_id) hợp lệ."""
    client, user, topic = auth_client
    second_topic = Topic(name='Business English', user_id=user.id)
    db.session.add(second_topic)
    db.session.commit()

    resp = client.post(f'/add_word/{topic.id}', data={
        'term': 'leverage',
        'definition': 'tận dụng tối đa',
        'topic_id': str(second_topic.id),
    }, follow_redirects=False)

    assert resp.status_code == 302
    saved = Word.query.filter_by(term='leverage').first()
    assert saved is not None
    assert saved.topic_id == topic.id


def test_post_add_word_invalid_select_field(auth_client):
    """5. POST với giá trị SelectField không hợp lệ không gây 500 và không lưu DB."""
    client, _, topic = auth_client
    resp = client.post(f'/add_word/{topic.id}', data={
        'term': 'ephemeral',
        'definition': 'ngắn ngủi, phù du',
        'topic_id': '999999',
    }, follow_redirects=False)

    assert resp.status_code == 200
    assert Word.query.filter_by(term='ephemeral').first() is None


def test_word_form_empty_choices_does_not_raise_type_error(app_ctx):
    """6. Trường hợp choices không có dữ liệu không gây TypeError: Choices cannot be None."""
    app, _, _ = app_ctx
    with app.test_request_context('/add_word/1', method='POST'):
        form = WordForm(formdata=MultiDict({
            'term': 'serendipity',
            'definition': 'sự tình cờ may mắn',
            'topic_id': '1',
        }))
        assert form.topic_id.choices == []
        assert form.validate() is False
