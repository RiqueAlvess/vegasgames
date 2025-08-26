from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.conf import settings

class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    credits = models.IntegerField(default=settings.GAME_SETTINGS['INITIAL_CREDITS'])
    total_games = models.IntegerField(default=0)
    total_wins = models.IntegerField(default=0)
    total_credits_won = models.IntegerField(default=0)
    total_credits_lost = models.IntegerField(default=0)
    best_completion_time = models.DurationField(null=True, blank=True)
    vip_level = models.IntegerField(default=1)  # 1=Bronze, 2=Prata, 3=Ouro
    created_at = models.DateTimeField(auto_now_add=True)
    last_played = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"🎰 {self.user.username} - {self.credits} créditos"
    
    @property
    def win_rate(self):
        if self.total_games == 0:
            return 0
        return round((self.total_wins / self.total_games) * 100, 1)
    
    @property
    def vip_status(self):
        vip_names = {1: "🥉 Bronze", 2: "🥈 Prata", 3: "🥇 Ouro"}
        return vip_names.get(self.vip_level, "🥉 Bronze")
    
    @property
    def net_profit(self):
        return self.total_credits_won - self.total_credits_lost
    
    def update_vip_level(self):
        """Atualiza nível VIP baseado no total de créditos ganhos"""
        if self.total_credits_won >= 50000:
            self.vip_level = 3  # Ouro
        elif self.total_credits_won >= 20000:
            self.vip_level = 2  # Prata
        else:
            self.vip_level = 1  # Bronze
        self.save()

class GameSession(models.Model):
    """Representa uma sessão completa do jogo (3 níveis)"""
    DIFFICULTY_CHOICES = [
        (1, '💚 Fácil (3 vidas)'),
        (2, '💛 Médio (2 vidas)'),
        (3, '❤️ Difícil (1 vida)'),
    ]
    
    DIFFICULTY_MULTIPLIERS = settings.GAME_SETTINGS['DIFFICULTY_MULTIPLIERS']
    
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    difficulty = models.IntegerField(choices=DIFFICULTY_CHOICES)
    bet_amount = models.IntegerField()
    
    # Resultados
    completed = models.BooleanField(default=False)
    levels_completed = models.IntegerField(default=0)  # 0-3 níveis
    total_deaths = models.IntegerField(default=0)
    completion_time = models.DurationField(null=True, blank=True)
    credits_won = models.IntegerField(default=0)
    
    # Níveis específicos jogados
    random_levels = models.JSONField(default=list)  # [12, 5, 23] por exemplo
    
    # Timestamps
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    
    def __str__(self):
        status = "✅ Completo" if self.completed else f"❌ Incompleto ({self.levels_completed}/3)"
        return f"{self.user.username} - {self.get_difficulty_display()} - {status}"
    
    @property
    def multiplier(self):
        return self.DIFFICULTY_MULTIPLIERS.get(self.difficulty, 2)
    
    @property
    def max_possible_winnings(self):
        """Ganhos máximos se completar todos os 3 níveis"""
        base_win = self.bet_amount * self.multiplier
        completion_bonus = settings.GAME_SETTINGS['COMPLETION_BONUS']
        return base_win + completion_bonus
    
    @property
    def duration_formatted(self):
        if not self.completion_time:
            return "N/A"
        total_seconds = int(self.completion_time.total_seconds())
        minutes, seconds = divmod(total_seconds, 60)
        return f"{minutes:02d}:{seconds:02d}"
    
    class Meta:
        ordering = ['-started_at']
        verbose_name = 'Sessão de Jogo'
        verbose_name_plural = 'Sessões de Jogo'

class LevelAttempt(models.Model):
    """Representa cada tentativa individual de nível dentro de uma sessão"""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name='level_attempts')
    level_number = models.IntegerField()  # Número do nível no jogo original (1-30)
    level_order = models.IntegerField()   # Ordem na sessão (1, 2 ou 3)
    
    completed = models.BooleanField(default=False)
    deaths_in_level = models.IntegerField(default=0)
    coins_collected = models.IntegerField(default=0)
    time_spent = models.DurationField(null=True, blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Nível {self.level_number} - Ordem {self.level_order} - {'✅' if self.completed else '❌'}"
    
    class Meta:
        ordering = ['level_order']

class Achievement(models.Model):
    """Sistema de conquistas para gamificação"""
    ACHIEVEMENT_TYPES = [
        ('first_win', '🏆 Primeira Vitória'),
        ('speed_demon', '⚡ Demônio da Velocidade'),
        ('deathless', '😇 Sem Mortes'),
        ('high_roller', '💎 Apostador Alto'),
        ('level_master', '👑 Mestre dos Níveis'),
        ('lucky_streak', '🍀 Sequência da Sorte'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    achievement_type = models.CharField(max_length=20, choices=ACHIEVEMENT_TYPES)
    title = models.CharField(max_length=100)
    description = models.TextField()
    reward_credits = models.IntegerField(default=0)
    earned_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.user.username} - {self.title}"
    
    class Meta:
        unique_together = ['user', 'achievement_type']

# Signals para criar perfil automaticamente
@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.create(user=instance)
        
        # Dar conquista de boas-vindas
        Achievement.objects.create(
            user=instance,
            achievement_type='first_win',
            title='🎰 Bem-vindo ao Vegas Casino!',
            description=f'Você ganhou {settings.GAME_SETTINGS["INITIAL_CREDITS"]} créditos de boas-vindas!',
            reward_credits=0
        )