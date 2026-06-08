$(document).ready(function() {
    // Загрузка списка статей
    loadArticles();

    // Поиск по заголовкам (фильтрация на клиенте)
    $('#searchBox').on('input', function() {
        var filter = $(this).val().toLowerCase();
        $('#articlesList li').each(function() {
            var text = $(this).text().toLowerCase();
            $(this).toggle(text.indexOf(filter) > -1);
        });
    });

    // Кнопка добавления статьи
    $('#addArticleBtn').click(function() {
        showCreateForm();
    });

    // Отправка вопроса чат-боту
    $('#sendQuestionBtn').click(function() {
        sendQuestion();
    });
    $('#chatInput').keypress(function(e) {
        if (e.which == 13) { // Enter
            sendQuestion();
        }
    });

    // Делегирование кликов по статье
    $('#articlesList').on('click', 'li', function() {
        var articleId = $(this).data('id');
        loadArticle(articleId);
    });

    // Делегирование кликов по ссылкам источников
    $('#chatHistory').on('click', '.source-link', function() {
        var articleId = $(this).data('article-id');
        loadArticle(articleId);
    });
});

function loadArticles() {
    $.get('/api/articles', function(data) {
        var list = $('#articlesList');
        list.empty();
        data.forEach(function(article) {
            var li = $('<li>').text(article.title).data('id', article.id);
            list.append(li);
        });
    });
}

function loadArticle(id) {
    $.get('/api/articles/' + id, function(article) {
        var html = '<div class="article-view">';
        html += '<div class="article-actions"><button onclick="editArticle(\'' + id + '\')">Редактировать</button>';
        html += '<button onclick="deleteArticle(\'' + id + '\')">Удалить</button></div>';
        html += '<h1>' + escapeHtml(article.title) + '</h1>';
        html += '<div class="article-meta">Создано: ' + new Date(article.created_at*1000).toLocaleString() +
                ', Обновлено: ' + new Date(article.updated_at*1000).toLocaleString() + '</div>';
        html += '<div>' + article.tags.map(t => '<span class="tag">' + escapeHtml(t) + '</span>').join(' ') + '</div>';
        html += '<div class="article-body">' + escapeHtml(article.content) + '</div>';
        html += '</div>';
        $('#contentArea').html(html);
    }).fail(function() {
        alert('Статья не найдена');
    });
}

function showCreateForm() {
    var html = '<div class="edit-form">';
    html += '<h2>Новая статья</h2>';
    html += '<input type="text" id="newTitle" placeholder="Заголовок">';
    html += '<input type="text" id="newTags" placeholder="Теги (через запятую)">';
    html += '<textarea id="newContent" placeholder="Содержание статьи"></textarea>';
    html += '<div><button onclick="createArticle()">Сохранить</button> <button onclick="cancelEdit()">Отмена</button></div>';
    html += '</div>';
    $('#contentArea').html(html);
}

function createArticle() {
    var title = $('#newTitle').val().trim();
    var tags = $('#newTags').val().split(',').map(t => t.trim()).filter(t => t);
    var content = $('#newContent').val().trim();
    if (!title || !content) {
        alert('Заголовок и содержание обязательны');
        return;
    }
    $.ajax({
        url: '/api/articles',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({
            title: title,
            content: content,
            tags: tags
        }),
        success: function(resp) {
            loadArticles();
            loadArticle(resp.id);
        },
        error: function() { alert('Ошибка сохранения'); }
    });
}

function editArticle(id) {
    $.get('/api/articles/' + id, function(article) {
        var html = '<div class="edit-form">';
        html += '<h2>Редактирование статьи</h2>';
        html += '<input type="text" id="editTitle" value="' + escapeHtml(article.title) + '">';
        html += '<input type="text" id="editTags" value="' + article.tags.join(', ') + '">';
        html += '<textarea id="editContent">' + article.content + '</textarea>';
        html += '<div><button onclick="updateArticle(\'' + id + '\')">Сохранить</button> ' +
                '<button onclick="cancelEdit()">Отмена</button></div>';
        html += '</div>';
        $('#contentArea').html(html);
    });
}

function updateArticle(id) {
    var title = $('#editTitle').val().trim();
    var tags = $('#editTags').val().split(',').map(t => t.trim()).filter(t => t);
    var content = $('#editContent').val().trim();
    if (!title || !content) {
        alert('Заголовок и содержание обязательны');
        return;
    }
    $.ajax({
        url: '/api/articles/' + id,
        method: 'PUT',
        contentType: 'application/json',
        data: JSON.stringify({
            title: title,
            content: content,
            tags: tags
        }),
        success: function() {
            loadArticles();
            loadArticle(id);
        },
        error: function() { alert('Ошибка обновления'); }
    });
}

function deleteArticle(id) {
    if (!confirm('Удалить статью?')) return;
    $.ajax({
        url: '/api/articles/' + id,
        method: 'DELETE',
        success: function() {
            loadArticles();
            $('#contentArea').html('<div class="welcome"><h2>Статья удалена</h2></div>');
        },
        error: function() { alert('Ошибка удаления'); }
    });
}

function cancelEdit() {
    $('#contentArea').html('<div class="welcome"><h2>Выберите статью</h2></div>');
}

function sendQuestion() {
    var question = $('#chatInput').val().trim();
    if (!question) return;
    // Добавить сообщение пользователя
    $('#chatHistory').append('<div class="message user-message">' + escapeHtml(question) + '</div>');
    $('#chatInput').val('');
    // Показать индикатор загрузки
    var loadingId = 'loading_' + Date.now();
    $('#chatHistory').append('<div class="message bot-message" id="' + loadingId + '"><em>Печатает...</em></div>');
    $('#chatHistory').scrollTop($('#chatHistory')[0].scrollHeight);

    $.ajax({
        url: '/api/chat',
        method: 'POST',
        contentType: 'application/json',
        data: JSON.stringify({question: question}),
        success: function(data) {
            $('#' + loadingId).remove();
            var answerHtml = '<div class="message bot-message">' + escapeHtml(data.answer) + '</div>';
            if (data.sources && data.sources.length > 0) {
                answerHtml += '<div class="sources">Источники: ';
                data.sources.forEach(function(src, idx) {
                    answerHtml += '<span class="source-link" data-article-id="' + src.id + '">' + escapeHtml(src.title) + '</span>';
                    if (idx < data.sources.length - 1) answerHtml += ', ';
                });
                answerHtml += '</div>';
            }
            $('#chatHistory').append(answerHtml);
            $('#chatHistory').scrollTop($('#chatHistory')[0].scrollHeight);
        },
        error: function() {
            $('#' + loadingId).remove();
            $('#chatHistory').append('<div class="message bot-message">Ошибка при обращении к боту.</div>');
        }
    });
    // $.post('/api/chat', JSON.stringify({question: question}), function(data) {
    //     $('#' + loadingId).remove();
    //     var answerHtml = '<div class="message bot-message">' + escapeHtml(data.answer) + '</div>';
    //     if (data.sources && data.sources.length > 0) {
    //         answerHtml += '<div class="sources">Источники: ';
    //         data.sources.forEach(function(src, idx) {
    //             answerHtml += '<span class="source-link" data-article-id="' + src.id + '">' + escapeHtml(src.title) + '</span>';
    //             if (idx < data.sources.length - 1) answerHtml += ', ';
    //         });
    //         answerHtml += '</div>';
    //     }
    //     $('#chatHistory').append(answerHtml);
    //     $('#chatHistory').scrollTop($('#chatHistory')[0].scrollHeight);
    // }, 'json').fail(function() {
    //     $('#' + loadingId).remove();
    //     $('#chatHistory').append('<div class="message bot-message">Ошибка при обращении к боту.</div>');
    // });
}

function escapeHtml(text) {
    var map = {
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#039;'
    };
    return text.replace(/[&<>"']/g, function(m) { return map[m]; });
}