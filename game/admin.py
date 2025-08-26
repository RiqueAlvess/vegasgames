from django.contrib import admin
from django.db.models import Sum, Avg, Count
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from .models import UserProfile, GameSession, LevelAttempt, Achievement

@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = [
        'user_display', 'credits_display', 'vip_status_display', 
        'total_games', 'win_rate_display', 'net_profit_display',
        'best_time_display', 'last_played'
    ]
    list_filter = ['vip_level', 'created_at', 'last_played']
    search_fields = ['user__username', 'user__email', 'user__first_name', 'user__last_name']
    readonly_fields = ['created_at', 'last_played', 'win_rate_display', 'net_profit_display']
    
    fieldsets = (
        ('👤 Usuário', {
            'fields': ('user', 'created_at', 'last_played')
        }),
        ('💰 Créditos & Status', {
            'fields': ('credits', 'vip_level'),
            'classes': ('wide',),
        }),
        ('📊 Estatísticas de Jogo', {
            'fields': (
                ('total_games', 'total_wins', 'win_rate_display'),
                ('total_credits_won', 'total_credits_lost', 'net_profit_display'),
                'best_completion_time'
            ),
            'classes': ('collapse',),
        }),
    )
    
    actions = ['add_credits', 'upgrade_vip', 'reset_stats']
    
    def user_display(self, obj):
        return format_html(
            '<strong>{}</strong><br><small>{}</small>',
            obj.user.username,
            obj.user.email
        )
    user_display.short_description = '👤 Usuário'
    
    def credits_display(self, obj):
        color = 'green' if obj.credits >= 1000 else 'orange' if obj.credits >= 100 else 'red'
        return format_html(
            '<span style="color: {}; font-weight: bold;">💰 {}</span>',
            color, obj.credits
        )
    credits_display.short_description = '💰 Créditos'
    
    def vip_status_display(self, obj):
        colors = {1: '#CD7F32', 2: '#C0C0C0', 3: '#FFD700'}  # Bronze, Prata, Ouro
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}</span>',
            colors.get(obj.vip_level, '#CD7F32'),
            obj.vip_status
        )
    vip_status_display.short_description = '👑 Status VIP'
    
    def win_rate_display(self, obj):
        rate = obj.win_rate
        color = 'green' if rate >= 70 else 'orange' if rate >= 50 else 'red'
        return format_html(
            '<span style="color: {};">📈 {}%</span>',
            color, rate
        )
    win_rate_display.short_description = '📈 Taxa Vitória'
    
    def net_profit_display(self, obj):
        profit = obj.net_profit
        color = 'green' if profit > 0 else 'red'
        symbol = '+' if profit > 0 else ''
        return format_html(
            '<span style="color: {}; font-weight: bold;">{}{}</span>',
            color, symbol, profit
        )
    net_profit_display.short_description = '💹 Lucro Líquido'
    
    def best_time_display(self, obj):
        if obj.best_completion_time:
            total_seconds = int(obj.best_completion_time.total_seconds())
            minutes, seconds = divmod(total_seconds, 60)
            return f"⏱️ {minutes:02d}:{seconds:02d}"
        return "⏱️ N/A"
    best_time_display.short_description = '⏱️ Melhor Tempo'
    
    def add_credits(self, request, queryset):
        for profile in queryset:
            profile.credits += 500
            profile.save()
        self.message_user(request, f"Adicionados 500 créditos para {queryset.count()} usuários.")
    add_credits.short_description = "💰 Adicionar 500 créditos"
    
    def upgrade_vip(self, request, queryset):
        for profile in queryset:
            if profile.vip_level < 3:
                profile.vip_level += 1
                profile.save()
        self.message_user(request, f"VIP atualizado para {queryset.count()} usuários.")
    upgrade_vip.short_description = "👑 Promover VIP"

class LevelAttemptInline(admin.TabularInline):
    model = LevelAttempt
    extra = 0
    readonly_fields = ['created_at']
    fields = ['level_order', 'level_number', 'completed', 'deaths_in_level', 'coins_collected', 'time_spent']

@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    list_display = [
        'session_display', 'user', 'difficulty_display', 'bet_amount',
        'progress_display', 'result_display', 'credits_won',
        'duration_display', 'started_at'
    ]
    list_filter = ['difficulty', 'completed', 'started_at', 'finished_at']
    search_fields = ['user__username']
    readonly_fields = ['started_at', 'finished_at', 'duration_formatted']
    date_hierarchy = 'started_at'
    inlines = [LevelAttemptInline]
    
    fieldsets = (
        ('🎮 Informações da Sessão', {
            'fields': (
                ('user', 'difficulty'),
                ('bet_amount', 'credits_won'),
                ('started_at', 'finished_at', 'duration_formatted')
            )
        }),
        ('🎯 Progresso & Resultados', {
            'fields': (
                ('completed', 'levels_completed', 'total_deaths'),
                ('completion_time', 'random_levels')
            ),
            'classes': ('wide',),
        }),
    )
    
    def session_display(self, obj):
        return format_html('🎮 Sessão #{} ', obj.id)
    session_display.short_description = '🎮 ID'
    
    def difficulty_display(self, obj):
        colors = {1: 'green', 2: 'orange', 3: 'red'}
        icons = {1: '💚', 2: '💛', 3: '❤️'}
        return format_html(
            '<span style="color: {};">{} {}</span>',
            colors.get(obj.difficulty, 'gray'),
            icons.get(obj.difficulty, '❓'),
            obj.get_difficulty_display().replace('(', '<br><small>(').replace(')', ')</small>')
        )
    difficulty_display.short_description = '🎯 Dificuldade'
    
    def progress_display(self, obj):
        return format_html(
            '📊 {}/3<br><small>💀 {} mortes</small>',
            obj.levels_completed,
            obj.total_deaths
        )
    progress_display.short_description = '📊 Progresso'
    
    def result_display(self, obj):
        if obj.completed:
            return format_html(
                '<span style="color: green; font-weight: bold;">✅ COMPLETO</span><br>'
                '<small>💰 +{} créditos</small>',
                obj.credits_won
            )
        else:
            return format_html(
                '<span style="color: red;">❌ INCOMPLETO</span><br>'
                '<small>💸 -{} créditos</small>',
                obj.bet_amount
            )
    result_display.short_description = '🏆 Resultado'
    
    def duration_display(self, obj):
        if obj.completion_time:
            return f"⏱️ {obj.duration_formatted}"
        return "⏱️ Em andamento..."
    duration_display.short_description = '⏱️ Duração'
    
    def get_readonly_fields(self, request, obj=None):
        if obj:  # Editando objeto existente
            return self.readonly_fields + ['user', 'difficulty', 'bet_amount', 'random_levels']
        return self.readonly_fields

@admin.register(LevelAttempt)
class LevelAttemptAdmin(admin.ModelAdmin):
    list_display = [
        'session', 'level_display', 'order_display', 'result_display',
        'deaths_display', 'coins_display', 'time_display'
    ]
    list_filter = ['completed', 'level_order', 'created_at']
    search_fields = ['session__user__username']
    readonly_fields = ['created_at']
    
    def level_display(self, obj):
        return format_html('🎯 Nível {}', obj.level_number)
    level_display.short_description = '🎯 Nível'
    
    def order_display(self, obj):
        return format_html('#{}/3', obj.level_order)
    order_display.short_description = '📊 Ordem'
    
    def result_display(self, obj):
        if obj.completed:
            return format_html('<span style="color: green;">✅ Completo</span>')
        return format_html('<span style="color: red;">❌ Falhou</span>')
    result_display.short_description = '🏆 Resultado'
    
    def deaths_display(self, obj):
        color = 'green' if obj.deaths_in_level == 0 else 'red'
        return format_html(
            '<span style="color: {};">💀 {}</span>',
            color, obj.deaths_in_level
        )
    deaths_display.short_description = '💀 Mortes'
    
    def coins_display(self, obj):
        return format_html('🪙 {}', obj.coins_collected)
    coins_display.short_description = '🪙 Moedas'
    
    def time_display(self, obj):
        if obj.time_spent:
            seconds = int(obj.time_spent.total_seconds())
            return f"⏱️ {seconds}s"
        return "⏱️ N/A"
    time_display.short_description = '⏱️ Tempo'

@admin.register(Achievement)
class AchievementAdmin(admin.ModelAdmin):
    list_display = ['user', 'title', 'achievement_type', 'reward_display', 'earned_at']
    list_filter = ['achievement_type', 'earned_at']
    search_fields = ['user__username', 'title']
    readonly_fields = ['earned_at']
    
    def reward_display(self, obj):
        if obj.reward_credits > 0:
            return format_html(
                '<span style="color: gold; font-weight: bold;">🏆 +{} créditos</span>',
                obj.reward_credits
            )
        return "🏆 Sem recompensa"
    reward_display.short_description = '🏆 Recompensa'

# Customizações adicionais do admin
admin.site.site_header = "🎰 Vegas Casino - Painel Administrativo"
admin.site.site_title = "Vegas Casino Admin"
admin.site.index_title = "Bem-vindo ao Casino Management System"