from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib import messages
from django.http import JsonResponse
from django.db import transaction
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings
from django.utils import timezone
from datetime import timedelta
import json
import random
import logging

from .models import UserProfile, GameSession, LevelAttempt, Achievement

logger = logging.getLogger(__name__)

def signup_view(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'🎰 Conta criada! Você ganhou {settings.GAME_SETTINGS["INITIAL_CREDITS"]} créditos de boas-vindas!')
            return redirect('dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'registration/signup.html', {'form': form})

@login_required
def dashboard_view(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    recent_sessions = GameSession.objects.filter(user=request.user)[:10]
    recent_achievements = Achievement.objects.filter(user=request.user).order_by('-earned_at')[:5]
    
    # Estatísticas para gráficos
    stats = {
        'total_sessions': GameSession.objects.filter(user=request.user).count(),
        'completed_sessions': GameSession.objects.filter(user=request.user, completed=True).count(),
        'favorite_difficulty': get_favorite_difficulty(request.user),
        'average_completion_time': get_average_completion_time(request.user),
    }
    
    context = {
        'profile': profile,
        'recent_sessions': recent_sessions,
        'recent_achievements': recent_achievements,
        'stats': stats,
        'multipliers': settings.GAME_SETTINGS['DIFFICULTY_MULTIPLIERS'],
    }
    return render(request, 'game/dashboard.html', context)

@login_required
def play_view(request):
    profile, created = UserProfile.objects.get_or_create(user=request.user)
    min_bet = settings.GAME_SETTINGS['MIN_BET']
    
    context = {
        'profile': profile,
        'min_bet': min_bet,
        'max_bet': min(settings.GAME_SETTINGS['MAX_BET'], profile.credits),
        'multipliers': settings.GAME_SETTINGS['DIFFICULTY_MULTIPLIERS'],
        'completion_bonus': settings.GAME_SETTINGS['COMPLETION_BONUS'],
    }
    return render(request, 'game/play.html', context)

@login_required
@csrf_exempt
def start_game_session(request):
    """API endpoint para iniciar uma nova sessão de jogo"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        difficulty = int(data.get('difficulty'))
        bet_amount = int(data.get('bet_amount'))
        
        profile = UserProfile.objects.get(user=request.user)
        
        # Validações
        if difficulty not in [1, 2, 3]:
            return JsonResponse({'error': 'Dificuldade inválida'}, status=400)
            
        if bet_amount < settings.GAME_SETTINGS['MIN_BET']:
            return JsonResponse({'error': f'Aposta mínima: {settings.GAME_SETTINGS["MIN_BET"]} créditos'}, status=400)
            
        if bet_amount > profile.credits:
            return JsonResponse({'error': 'Créditos insuficientes!'}, status=400)
        
        # Gerar 3 níveis aleatórios (baseado no jogo original que tem 30 níveis)
        random_levels = random.sample(range(1, 31), 3)
        
        # Criar sessão de jogo
        with transaction.atomic():
            # Debitar créditos
            profile.credits -= bet_amount
            profile.total_games += 1
            profile.save()
            
            # Criar sessão
            session = GameSession.objects.create(
                user=request.user,
                difficulty=difficulty,
                bet_amount=bet_amount,
                random_levels=random_levels,
            )
        
        return JsonResponse({
            'session_id': session.id,
            'random_levels': random_levels,
            'difficulty': difficulty,
            'max_lives': 4 - difficulty,  # 3 vidas=fácil, 2=médio, 1=difícil
            'multiplier': settings.GAME_SETTINGS['DIFFICULTY_MULTIPLIERS'][difficulty],
            'credits_after_bet': profile.credits,
            'max_possible_winnings': session.max_possible_winnings,
        })
        
    except Exception as e:
        logger.error(f"Erro ao iniciar sessão: {e}")
        return JsonResponse({'error': 'Erro interno do servidor'}, status=500)

@login_required
@csrf_exempt
def update_level_progress(request):
    """API endpoint para atualizar progresso de um nível específico"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        session_id = data.get('session_id')
        level_number = data.get('level_number')
        level_order = data.get('level_order')  # 1, 2 ou 3
        completed = data.get('completed', False)
        deaths_in_level = data.get('deaths', 0)
        coins_collected = data.get('coins', 0)
        time_spent_seconds = data.get('time_spent', 0)
        
        session = GameSession.objects.get(id=session_id, user=request.user)
        
        # Criar ou atualizar tentativa de nível
        level_attempt, created = LevelAttempt.objects.get_or_create(
            session=session,
            level_number=level_number,
            level_order=level_order,
            defaults={
                'completed': completed,
                'deaths_in_level': deaths_in_level,
                'coins_collected': coins_collected,
                'time_spent': timedelta(seconds=time_spent_seconds),
            }
        )
        
        if not created:
            # Atualizar existente
            level_attempt.completed = completed
            level_attempt.deaths_in_level = deaths_in_level
            level_attempt.coins_collected = coins_collected
            level_attempt.time_spent = timedelta(seconds=time_spent_seconds)
            level_attempt.save()
        
        # Atualizar estatísticas da sessão
        session.total_deaths = sum(attempt.deaths_in_level for attempt in session.level_attempts.all())
        session.levels_completed = session.level_attempts.filter(completed=True).count()
        session.save()
        
        return JsonResponse({
            'success': True,
            'levels_completed': session.levels_completed,
            'total_deaths': session.total_deaths,
        })
        
    except GameSession.DoesNotExist:
        return JsonResponse({'error': 'Sessão não encontrada'}, status=404)
    except Exception as e:
        logger.error(f"Erro ao atualizar progresso: {e}")
        return JsonResponse({'error': 'Erro interno do servidor'}, status=500)

@login_required
@csrf_exempt  
def finish_game_session(request):
    """API endpoint para finalizar sessão e calcular recompensas"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Método não permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        session_id = data.get('session_id')
        total_time_seconds = data.get('total_time', 0)
        game_completed = data.get('completed', False)
        
        with transaction.atomic():
            session = GameSession.objects.select_for_update().get(id=session_id, user=request.user)
            profile = UserProfile.objects.select_for_update().get(user=request.user)
            
            # Atualizar sessão
            session.completed = game_completed
            session.completion_time = timedelta(seconds=total_time_seconds)
            session.finished_at = timezone.now()
            
            # Calcular recompensas
            credits_won = 0
            if game_completed:
                # Ganhos base * multiplicador + bônus de conclusão
                base_winnings = session.bet_amount * session.multiplier
                completion_bonus = settings.GAME_SETTINGS['COMPLETION_BONUS']
                credits_won = base_winnings + completion_bonus
                
                # Adicionar créditos
                profile.credits += credits_won
                profile.total_wins += 1
                profile.total_credits_won += credits_won
                
                # Atualizar melhor tempo
                if not profile.best_completion_time or session.completion_time < profile.best_completion_time:
                    profile.best_completion_time = session.completion_time
            else:
                profile.total_credits_lost += session.bet_amount
            
            session.credits_won = credits_won
            session.save()
            profile.save()
            
            # Atualizar nível VIP
            profile.update_vip_level()
            
            # Verificar conquistas
            check_achievements(request.user, session)
        
        return JsonResponse({
            'success': True,
            'completed': game_completed,
            'credits_won': credits_won,
            'new_balance': profile.credits,
            'total_deaths': session.total_deaths,
            'completion_time': session.duration_formatted,
            'vip_level': profile.vip_status,
        })
        
    except GameSession.DoesNotExist:
        return JsonResponse({'error': 'Sessão não encontrada'}, status=404)
    except Exception as e:
        logger.error(f"Erro ao finalizar sessão: {e}")
        return JsonResponse({'error': 'Erro interno do servidor'}, status=500)

@login_required
def game_result_view(request, session_id):
    """Página de resultado detalhado da sessão"""
    try:
        session = GameSession.objects.get(id=session_id, user=request.user)
        profile = UserProfile.objects.get(user=request.user)
        level_attempts = session.level_attempts.all()
        
        context = {
            'session': session,
            'profile': profile,
            'level_attempts': level_attempts,
        }
        return render(request, 'game/result.html', context)
    except GameSession.DoesNotExist:
        messages.error(request, 'Sessão de jogo não encontrada!')
        return redirect('dashboard')

# Funções auxiliares
def get_favorite_difficulty(user):
    """Retorna a dificuldade mais jogada pelo usuário"""
    sessions = GameSession.objects.filter(user=user)
    if not sessions:
        return None
    
    difficulty_counts = {}
    for session in sessions:
        difficulty_counts[session.difficulty] = difficulty_counts.get(session.difficulty, 0) + 1
    
    return max(difficulty_counts, key=difficulty_counts.get) if difficulty_counts else None

def get_average_completion_time(user):
    """Retorna tempo médio de conclusão"""
    completed_sessions = GameSession.objects.filter(user=user, completed=True, completion_time__isnull=False)
    if not completed_sessions:
        return None
    
    total_seconds = sum(session.completion_time.total_seconds() for session in completed_sessions)
    avg_seconds = total_seconds / len(completed_sessions)
    return timedelta(seconds=avg_seconds)

def check_achievements(user, session):
    """Verifica e concede conquistas baseadas na sessão atual"""
    profile = UserProfile.objects.get(user=user)
    
    # Primeira vitória
    if session.completed and profile.total_wins == 1:
        Achievement.objects.get_or_create(
            user=user,
            achievement_type='first_win',
            defaults={
                'title': '🏆 Primeira Vitória!',
                'description': 'Completou sua primeira sessão de jogo!',
                'reward_credits': 100,
            }
        )
    
    # Sem mortes
    if session.completed and session.total_deaths == 0:
        achievement, created = Achievement.objects.get_or_create(
            user=user,
            achievement_type='deathless',
            defaults={
                'title': '😇 Anjo da Guarda',
                'description': 'Completou uma sessão sem morrer nenhuma vez!',
                'reward_credits': 200,
            }
        )
        if created:
            profile.credits += 200
            profile.save()
    
    # Velocidade
    if session.completed and session.completion_time and session.completion_time.total_seconds() < 300:  # 5 minutos
        Achievement.objects.get_or_create(
            user=user,
            achievement_type='speed_demon',
            defaults={
                'title': '⚡ Demônio da Velocidade',
                'description': 'Completou uma sessão em menos de 5 minutos!',
                'reward_credits': 150,
            }
        )