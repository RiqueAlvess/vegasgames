from django.urls import path
from . import views

# URLs principais da plataforma
urlpatterns = [
    # Páginas principais
    path('dashboard/', views.dashboard_view, name='dashboard'),
    path('play/', views.play_view, name='play'),
    path('result/<int:session_id>/', views.game_result_view, name='result'),
    path('accounts/signup/', views.signup_view, name='signup'),
    
    # APIs para integração com o jogo JavaScript
    path('api/game/start/', views.start_game_session, name='api_start_game'),
    path('api/game/update-level/', views.update_level_progress, name='api_update_level'),
    path('api/game/finish/', views.finish_game_session, name='api_finish_game'),
]

# Nomes das URLs para fácil referência nos templates:
# {% url 'dashboard' %} - Dashboard principal
# {% url 'play' %} - Página de jogo
# {% url 'result' session.id %} - Resultado da sessão
# {% url 'signup' %} - Criar conta
# 
# APIs JavaScript:
# /api/game/start/ - POST: {difficulty: 1-3, bet_amount: int}
# /api/game/update-level/ - POST: {session_id, level_number, level_order, completed, deaths, coins, time_spent}
# /api/game/finish/ - POST: {session_id, total_time, completed}