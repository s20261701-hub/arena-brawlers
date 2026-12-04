# ===== src/core/bootstrap.py =====
# Arena Brawlers 13.4 — native supersampling, AI fixes, no highlights
# Static OOP: shared Fighter engine, per-brawler combat classes, FloatStatus component.
# Shared constructors, attack preparation, draw pose and sprite caches; no runtime class replacements.
# All gameplay definitions and registrations load before the entry point at EOF.
# Sections: shared physics/rendering, Fighter/Projectile, match loop, UI/profile,
# brawler balance extensions, Barley/Piper, Mina/Edgar.
# Compatibility: existing profile/map files and optional sprites are unchanged.
import os
import sys
import tempfile
import traceback
_SELF_TEST = '--self-test' in sys.argv
if _SELF_TEST:
    os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
    os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')
    _test_home = tempfile.TemporaryDirectory(prefix='arena_brawlers_test_')
import random
import math
import heapq
from time import perf_counter
from collections import deque
from functools import lru_cache

# ===== src/data/settings.py =====
# === 10.0 TUNING: brawler roster / combat / special modes ====================
# These tables are the single source of truth; keep original public lookup names.
GAME_VERSION = '13.4'
SHOWDOWN_MODES = ('쇼다운','듀오 쇼다운')
SHOWDOWN_BOXES = 20
SHOWDOWN_STORM_START, SHOWDOWN_STORM_STEP = 20., 5.
CUBE_HP, CUBE_DAMAGE = 400, .10
CUBE_MODES = (*SHOWDOWN_MODES, '보스전')
ACTOR_MOVE_RADIUS = 13  # hitboxes and sprite sizes remain independent
MINA_REFLECT_BONUS = 30.
MINA_REFLECT_BONUS_MAX = 90.
MINA_REFLECT_LIMIT = 12  # safety cap; extra distance stops accumulating after 3 bounces
BRAWLER_DATA = {
    '셸리': dict(hp=7400, speed=133.5, damage=680, range=230.1, color=(85, 160, 245),
        reload=1.5, gadget_cd=(16, 18), lead_speed=309.9,
        hyper=('더블 배럴', 0.3, '슈퍼 쉘의 공격 범위 각도 33% 증가.', '일반 공격 투사체 속도 50% 증가.')),
    '엘 프리모': dict(hp=13000, speed=128.5, damage=3040, range=90, color=(230, 110, 65),
        reload=0.8, gadget_cd=(15, 20),
        hyper=('그래비티 드롭', 0.3, '궁극기 착지 지점으로 적을 끌어당김.', '평타 사거리와 반경 25% 증가, 2초간 초당 450 화상.')),
    '니타': dict(hp=8400, speed=120, damage=1920, range=180, color=(180, 105, 220),
        reload=1.1, gadget_cd=(13, 14), lead_speed=271.8,
        hyper=('메가 하이퍼 베어', 0.5, '강화 곰: HP 20%, 이동 속도 25% 증가 및 몸집 확대.', '일반 공격 투사체 속도, 폭, 사거리 25% 증가.')),
    '모티스': dict(hp=7600, speed=142.5, damage=2000, range=80.1, color=(170, 190, 220),
        reload=2.4, gadget_cd=(18, 24),
        hyper=('피의 부메랑', 0.3, '흡혈 박쥐가 돌아오며 다시 피해 및 회복.', '평타 1초 뒤 같은 돌진 경로에 1000 피해 유령 공격.')),
    '보': dict(hp=7600, speed=120, damage=1400, range=260.1, color=(220, 175, 65),
        reload=1.7, gadget_cd=(19, 8), lead_speed=279.9,
        hyper=('곰을 잡아라', 0.4, '지뢰 5개 설치, 기존 지뢰 유지.', '화살 4발, 폭발 반경 1~1.67타일 순차 증가.')),
    '포코': dict(hp=8000, speed=125, damage=1520, range=210, color=(100, 220, 132),
        reload=1.6, gadget_cd=(20, 24), lead_speed=250.0,
        hyper=('치유의 멜로디', 0.4, '궁극기 초과 회복량만큼 5초간 서서히 감소하는 보호막.', '일반 공격이 180도 부채꼴로 발사.')),
    '발리': dict(hp=5400, speed=125, damage=1600, range=219.9, color=(169, 214, 75),
        reload=2.0, gadget_cd=(18, 17), lead_speed=174.9,
        hyper=('분노의 병', 0.3, '거대한 병 3개, 반경 3타일 장판 및 덤불 파괴. 벽 유지.', '')),
    '파이퍼': dict(hp=5600, speed=125, damage=3600, range=300, color=(106, 189, 249),
        reload=2.3, gadget_cd=(18, 18), lead_speed=399.9,
        hyper=('펑펑펑', 0.35, '수류탄 6개, 체공 1.2초, 착지 반경 3타일 지형 파괴 및 4타일 넉백.', '')),
    '미나': dict(hp=7200, speed=133.33333333333334, damage=1600, range=240, color=(232, 155, 73),
        reload=1.4, gadget_cd=(22, 22), lead_speed=300.0,
        hyper=('트리플 허리케인', 0.3, '56.7도 3갈래 허리케인, 반사당 사거리 +1타일(최대 +3타일), 최대 5타일 끌어당김.', '')),
    '에드거': dict(hp=7400, speed=142.5, damage=2160, range=60, color=(78, 99, 162),
        reload=0.7, gadget_cd=(18, 17), lead_speed=350.0,
        hyper=('극대노', 0.33, '궁극기 사용 후 남은 하이퍼차지 동안 궁극기 충전 속도 +150%, 재장전 속도 +50%.', '평타 2회 추가: 사거리 4타일, 속도 2배, 피해 -50%.')),
    '메그': dict(hp=7400, speed=125, damage=300, range=219.9, color=(248, 177, 54),
        reload=1.1, gadget_cd=(17, 25), lead_speed=450.0,
        hyper=('초강력 텅스텐', 0.35, '강철 팔뚝 6.66타일, 탑승 시 1초간 50% 둔화', '메카 탄환 400 광역 폭발, 본체 약한 추적 탄환 3발')),
    '스타 노바': dict(hp=7400, speed=142.5, damage=960, range=170.1, color=(255, 211, 92),
        reload=1.6, gadget_cd=(20, 20), lead_speed=1500.0,
        hyper=('스타 노바: 하이퍼차지', 0.25, '슈퍼 돌진 중 무적, 변신 중 공격 간격 0.35초, 탄약 소모 없음', '')),
    '시리우스': dict(hp=6800, speed=125, damage=1200, range=219.9, color=(179, 104, 244),
        reload=1.6, gadget_cd=(20, 13), lead_speed=250.0,
        hyper=('무한의 힘!', 0.14, '새 그림자 HP 75%, 공격력 70%', '')),
    '더그': dict(hp=10400, speed=133.33333333333334, damage=2400, range=99.9, color=(235, 84, 158),
        reload=1.5, gadget_cd=(15, 15),
        hyper=('무료 토핑', 0.5, '하이퍼 궁 명중 즉시 아군 위치에서 평타 연동 (하이퍼 종료 시 해제)', '')),
}
BRAWLER_DATA['체스터'] = dict(hp=7600, speed=800/6, damage=1340, range=249.9, color=(40,173,176), reload=1.9, gadget_cd=(22,17), lead_speed=330., hyper=('바삭, 쫄깃, 꾸덕',.28,'캔디 팝 + 살미아키(반경 6타일) + 팝핑 캔디.','지속시간 +2초(총 7초), 방울 2배, 방울당 65% 피해, 탄퍼짐 확대.'))
BRAWLER_DATA['스파크'] = dict(hp=6500, speed=125, damage=2200, range=270., color=(81,211,241), reload=1.6, gadget_cd=(20,20), lead_speed=330., hyper=('과전류',.30,'정지탄 폭발: 1.5초 기절 및 바깥쪽 1타일 넉백.','기본 사거리 +3타일, 최대 3회 방향 전환, 이전 정지 지점 연쇄 폭발(중복 피해 없음).'))
BRAWLER_DATA['서지']=dict(hp=6600,speed=117.5,damage=2360,range=200.1,color=(225,53,92),reload=2.,gadget_cd=(15,22),lead_speed=350.,hyper=('5단계',.20,'궁 점프 5.33타일, 착지 8방향 840 피해 탄환. 평타 사거리·자동 분열 변화 없음.','탄약 1개로 0.125초 간격 2연발, 두 번째 피해·충전량 50%.'))
BRAWLER_DATA['데미안']=dict(hp=11200,speed=800/6,damage=1600,range=80.1,color=(169,69,81),reload=1.2,gadget_cd=(15,20),hyper=('불 속으로 뛰어들기',.35,'모쉬핏 내부 반경 5타일, 4초간 매초 1200 기본 피해, 궁·하차 충전 없음.',''))
BRAWLERS = {n:{k:d[k] for k in ('hp','speed','damage','range','color')} for n,d in BRAWLER_DATA.items()}
RELOAD = {n:d['reload'] for n,d in BRAWLER_DATA.items()}
GADGET_COOLDOWNS = {n:d['gadget_cd'] for n,d in BRAWLER_DATA.items()}
HYPER = {n:d['hyper'] for n,d in BRAWLER_DATA.items()}
LEAD_SPEEDS = {n:d['lead_speed'] for n,d in BRAWLER_DATA.items() if 'lead_speed' in d}
TEAM_RESPAWN = 6.0
PVE_RESPAWN = 15.0
BIG_MATCH_TIME = 120.0
BIG_CHARGE = .5
BIG_RECOVERY = .1
# Basket Brawl: all distances are world pixels; 1 tile = 30 px.
BASKET_RANGE, BASKET_SUPER_RANGE = 150., 200.1
BASKET_TIME, BASKET_SUPER_TIME = 1.2, .7
BASKET_RADIUS = 14
BASKET_SCORE_RADIUS, BASKET_BOUNCE_RADIUS = 21, 34
BASKET_PEAK, BASKET_RIM_HEIGHT = 85., 35.
BASKET_TRAVEL_SCALE, BASKET_RIM_SPEED = .5, 45.
BASKET_THREE_POINT = 180
SIRIUS_RANGE=219.9
SIRIUS_SPEED=250.
SIRIUS_GADGET_SPEED=SIRIUS_SPEED*1.30
SIRIUS_RADIUS=7.05
SIRIUS_BOMB_RADIUS=45.  # provisional: 1.5 tiles
SIRIUS_INTERVAL=.3

DOUG_RANGE=99.9; DOUG_SUPER_RANGE=279.9; DOUG_SUPER_RADIUS=19.95
DOUG_INTERVAL=.4; DOUG_HEAL_CHARGE=100./9600.; DOUG_SELF_CHARGE=DOUG_HEAL_CHARGE*.5

ROBOT_COLORS=((154,164,180),(159,81,215),(224,65,63),(242,195,45),(238,244,255))
ROBOT_HP=((4800,6800,11000,16200),(2000,3600,4600,6700),(3000,5400,6900,10080),(45000,55000,65000))
ROBOT_DAMAGE=((260,470,600,730),(630,1130,1450,1760),(400,720,920,1120),(600,640,680))
SUPPORT_HP=((3600,5100,8250,12150),(1500,2700,3450,5040),(0,4050,5175,7560))
ROBOT_NAMES=('근접 로봇','저격 로봇','소형 로봇','보스 로봇')
BOSS_LEVEL_NAMES=('보통','어려움','전문가','마스터','미친',*(f'미친 {i}' for i in range(2,16)))
BOSS_HP=(500000,550000,650000,800000,1000000,*(1000000+200000*i for i in range(1,15)))
BOSS_PUNCH=(800,1000,1200,1400,9400)
BOSS_ROCKET=(1200,1400,1700,2000,0)
BOSS_ROCKET_COUNT=(6,9,18,18,0)
BOSS_CHARGE=(1200,1400,1700,2000,0)
BOSS_LOB=(2000,2500,3000,3500,4000)
BOSS_SPEED=(60,75,90,105,180)
BOSS_STAGE_TIMES=(0,80,160,230,300)
BOSS_STAGE_UNLOCK=(0,2,4,5,6)

BOSS_STAGE_NAMES=('일반','화난','격노한','광폭화','신격화')
RUMBLE_COUNTS=((2,1,0),(2,1,1),(3,2,1),(3,2,3),(0,0,0),(3,3,3),(4,3,4),(5,4,5),(6,6,6))

BIG_HP_MULT=10
BIG_HP_BONUS=80000
BIG_DAMAGE=1.8
BIG_SPEED_BONUS=24.
BIG_RELOAD=.4
BIG_SUMMON=1.5
BIG_STUN_CAP=.5
BIG_KNOCKBACK=.3
BIG_SLOW_REMAIN=.5


def check_tuning():
    """Fast configuration validation without display, Pygame, or saved data."""
    if len(BRAWLER_DATA)!=18:raise ValueError('Expected 18 brawlers')
    for name,d in BRAWLER_DATA.items():
        if min(d['hp'],d['speed'],d['damage'],d['range'],d['reload'])<=0:raise ValueError(f'{name}: invalid stats')
        if len(d['gadget_cd'])!=2 or min(d['gadget_cd'])<=0:raise ValueError(f'{name}: invalid gadget cooldown')
        if len(d['hyper'])!=4 or not 0<d['hyper'][1]<=1:raise ValueError(f'{name}: invalid hyper charge')
    if not 0<BASKET_RIM_HEIGHT<BASKET_PEAK or not 0<BASKET_TRAVEL_SCALE<=1:raise ValueError('Invalid basket geometry')
    if not 0<BASKET_SCORE_RADIUS<BASKET_BOUNCE_RADIUS:raise ValueError('Invalid basket radius')
    if not 0<BASKET_TIME or not 0<BASKET_SUPER_TIME or not 0<BASKET_RANGE<BASKET_SUPER_RANGE:raise ValueError('Invalid basket shot')
    if tuple(sorted(BOSS_STAGE_TIMES))!=BOSS_STAGE_TIMES:raise ValueError('Invalid boss stage order')
    if len(BOSS_HP)!=len(BOSS_LEVEL_NAMES):raise ValueError('Invalid boss levels')
    if any(len(h)!=len(d) for h,d in zip(ROBOT_HP,ROBOT_DAMAGE)):raise ValueError('Invalid robot tiers')
    c=BRAWLER_DATA['체스터']
    if (c['hp'],c['speed'],c['damage'],c['range'],c['reload'],c['gadget_cd'],c['hyper'][1])!=(7600,800/6,1340,249.9,1.9,(22,17),.28):raise ValueError('Chester tuning mismatch')
    print(f'Arena Brawlers {GAME_VERSION}: tuning OK ({len(BRAWLER_DATA)} brawlers)')
if __name__=='__main__' and '--check-config' in sys.argv:
    check_tuning();sys.exit(0)

# ===== src/core/display.py =====
import pygame
pygame.display.init(); pygame.font.init()
WIDTH, HEIGHT = 1000, 700
BATTLE_FPS = 120  # Change to 60 or 144 if desired.
RESPAWN_PROTECTION = 2.0
REBUILD_TIME = 2.0
RESPAWN_MODES = ("브롤 볼","젬 그랩","하이스트","핫존","바운티","바스켓 브롤","빅 게임","로보 럼블","보스전")
PVE_MODES = ("로보 럼블","보스전")
NEW_MODES = ("바스켓 브롤","빅 게임",*PVE_MODES)
MAP_SIZES = {"쇼다운":(60,60),"듀오 쇼다운":(60,60),"바스켓 브롤":(21,17),"하이스트":(21,33),"빅 게임":(21,33),"로보 럼블":(64,64),"보스전":(60,60)}
def output_size132():
    # Automatic desktop fitting; gameplay and mouse coordinates remain logical.
    w,h=1500,1050
    try:
        desktop=pygame.display.get_desktop_sizes()[0]
        factor=min(1.,max(320,desktop[0]-24)/w,max(240,desktop[1]-84)/h)
        return max(1,round(w*factor)),max(1,round(h*factor))
    except (pygame.error,AttributeError,IndexError):return w,h
window_surface = pygame.display.set_mode(output_size132())
# ===== src/graphics/native134.py =====
# Physical pixels and logical gameplay units are deliberately separate.
RASTER134=2
_native_assets134={}
_native_bytes134=0
_NATIVE_LIMIT134=48*1024*1024

def register_native134(logical,physical):
    global _native_bytes134
    if physical.get_size()!=tuple(v*RASTER134 for v in logical.get_size()):return logical
    if logical in _native_assets134:
        old=_native_assets134.pop(logical);_native_bytes134-=old.get_pitch()*old.get_height()
    _native_assets134[logical]=physical;_native_bytes134+=physical.get_pitch()*physical.get_height()
    while _native_bytes134>_NATIVE_LIMIT134 and _native_assets134:
        key=next(iter(_native_assets134));old=_native_assets134.pop(key);_native_bytes134-=old.get_pitch()*old.get_height()
    return logical

def native_scale134(master,size):
    size=tuple(map(int,size));small=pygame.transform.smoothscale(master,size)
    physical=pygame.transform.smoothscale(master,tuple(v*RASTER134 for v in size))
    return register_native134(small,physical)

def cache_render_asset134(fn):
    from functools import wraps
    @wraps(fn)
    def render(*args,**kwargs):
        image=fn(*args,**kwargs)
        if not isinstance(image,NativeSurface134) and image not in _native_assets134 and min(image.get_size())>0:
            register_native134(image,native_image134(image))
        return image
    return render

def native_image134(img):
    if isinstance(img,NativeSurface134):return img.raw
    cached=_native_assets134.get(img)
    if cached is not None:return cached
    if min(img.get_size())<=0:return img
    raw=img if img.get_bitsize() in (24,32) else img.convert_alpha()
    scaled=pygame.transform.smoothscale(raw,tuple(v*RASTER134 for v in raw.get_size()))
    return scaled

def box134(r):
    if isinstance(r,pygame.Rect):values=(r.x,r.y,r.w,r.h)
    else:values=r
    return pygame.Rect(*(round(float(v)*RASTER134) for v in values))
def point134(p):return round(float(p[0])*RASTER134),round(float(p[1])*RASTER134)
def unbox134(r):return pygame.Rect(r.x//RASTER134,r.y//RASTER134,(r.w+RASTER134-1)//RASTER134,(r.h+RASTER134-1)//RASTER134)

class NativeSurface134:
    def __init__(self,size,flags=0,raw=None):
        self.raw=raw if raw is not None else pygame.Surface(tuple(v*RASTER134 for v in size),flags)
    def get_size(self):return tuple(v//RASTER134 for v in self.raw.get_size())
    def get_width(self):return self.raw.get_width()//RASTER134
    def get_height(self):return self.raw.get_height()//RASTER134
    def get_flags(self):return self.raw.get_flags()
    def get_clip(self):return unbox134(self.raw.get_clip())
    def set_clip(self,r=None):return self.raw.set_clip(None if r is None else box134(r))
    def fill(self,color,rect=None,special_flags=0):return unbox134(self.raw.fill(color,None if rect is None else box134(rect),special_flags))
    def copy(self):return NativeSurface134(self.get_size(),raw=self.raw.copy())
    def subsurface(self,r):return NativeSurface134(pygame.Rect(r).size,raw=self.raw.subsurface(box134(r)))
    def blit(self,src,dest,area=None,special_flags=0):
        if min(src.get_size())<=0:return pygame.Rect(0,0,0,0)
        q=dest.topleft if isinstance(dest,pygame.Rect) else dest
        # Native layers stay at physical resolution; other assets are filtered.
        if isinstance(src,NativeSurface134):image=src.raw
        else:image=native_image134(src)
        return unbox134(self.raw.blit(image,point134(q),None if area is None else box134(area),special_flags))

class NativeDraw134:
    def rect(self,s,c,r,width=0,**kw):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.rect(s.raw,c,box134(r),round(width*RASTER134),**{k:round(v*RASTER134) if k.startswith('border_') and v>=0 else v for k,v in kw.items()}))
        return pygame.draw.rect(s,c,r,width,**kw)
    def circle(self,s,c,p,r,width=0,**kw):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.circle(s.raw,c,point134(p),round(r*RASTER134),round(width*RASTER134),**kw))
        return pygame.draw.circle(s,c,p,r,width,**kw)
    def ellipse(self,s,c,r,width=0):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.ellipse(s.raw,c,box134(r),round(width*RASTER134)))
        return pygame.draw.ellipse(s,c,r,width)
    def polygon(self,s,c,pts,width=0):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.polygon(s.raw,c,[point134(p) for p in pts],round(width*RASTER134)))
        return pygame.draw.polygon(s,c,pts,width)
    def line(self,s,c,a,b,width=1):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.line(s.raw,c,point134(a),point134(b),round(width*RASTER134)))
        return pygame.draw.line(s,c,a,b,width)
    def lines(self,s,c,closed,pts,width=1):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.lines(s.raw,c,closed,[point134(p) for p in pts],round(width*RASTER134)))
        return pygame.draw.lines(s,c,closed,pts,width)
    def aaline(self,s,c,a,b,blend=1):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.aaline(s.raw,c,point134(a),point134(b),blend))
        return pygame.draw.aaline(s,c,a,b,blend)
    def aalines(self,s,c,closed,pts,blend=1):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.aalines(s.raw,c,closed,[point134(p) for p in pts],blend))
        return pygame.draw.aalines(s,c,closed,pts,blend)
    def arc(self,s,c,r,a,b,width=1):
        if isinstance(s,NativeSurface134):return unbox134(pygame.draw.arc(s.raw,c,box134(r),a,b,round(width*RASTER134)))
        return pygame.draw.arc(s,c,r,a,b,width)
draw134=NativeDraw134()
_native_fonts134={}

screen = NativeSurface134((WIDTH, HEIGHT))
pygame.display.set_caption(f"Arena Brawlers {GAME_VERSION}"); clock = pygame.time.Clock()
fullscreen = False
viewport = pygame.Rect(0, 0, WIDTH, HEIGHT)
_present_buffer = None
def display_size134():return (WIDTH*RASTER134,HEIGHT*RASTER134)
def configure_viewport():
    global viewport, _present_buffer
    w, h = window_surface.get_size()
    scale = min(w / WIDTH, h / HEIGHT)
    sw, sh = max(1, round(WIDTH * scale)), max(1, round(HEIGHT * scale))
    viewport = pygame.Rect((w-sw)//2, (h-sh)//2, sw, sh)
    _present_buffer = None
    if viewport.size != display_size134():
        _present_buffer = pygame.Surface(viewport.size, 0, screen.raw)
def toggle_fullscreen():
    global window_surface, fullscreen
    target = not fullscreen
    try:
        window_surface = pygame.display.set_mode((0, 0) if target else output_size132(), pygame.FULLSCREEN if target else 0)
        fullscreen = target
    except pygame.error:
        window_surface = pygame.display.set_mode(output_size132())
        fullscreen = False
    configure_viewport()
def logical_mouse(pos):
    return ((pos[0]-viewport.x)*WIDTH/viewport.w, (pos[1]-viewport.y)*HEIGHT/viewport.h)
def present():
    if viewport.size == display_size134():
        image = display_surface.raw
    else:
        pygame.transform.smoothscale(display_surface.raw, viewport.size, _present_buffer)
        image = _present_buffer
    if viewport.size != window_surface.get_size():
        window_surface.fill((0, 0, 0))
    window_surface.blit(image, viewport.topleft)
    pygame.display.flip()

configure_viewport()
effect_layer = NativeSurface134((WIDTH, HEIGHT), pygame.SRCALPHA)
# Pick an installed Korean-capable font instead of assuming Windows Malgun Gothic.
FONT_FAMILY = next((name for name in (
    "malgungothic", "NanumGothic", "Noto Sans CJK KR", "AppleGothic", "Arial Unicode MS"
) if pygame.font.match_font(name)), None)
def make_game_font(size, bold=False):
    font=pygame.font.SysFont(FONT_FAMILY, size, bold=bold) if FONT_FAMILY else pygame.font.Font(None, size)
    _native_fonts134[font]=pygame.font.SysFont(FONT_FAMILY,size*RASTER134,bold=bold) if FONT_FAMILY else pygame.font.Font(None,size*RASTER134)
    return font
FONT = make_game_font(21, True); SMALL = make_game_font(15); DAMAGE_FONT128 = make_game_font(18, True)
BIG = make_game_font(48, True)
WHITE = (255, 255, 255); BLACK = (20, 20, 25); BLUE = (65, 145, 245); RED = (235, 75, 75); YELLOW = (255, 215, 70)
GREEN = (48, 133, 91)
ARENA = pygame.Rect(35, 65, 930, 600)
NAMES = list(BRAWLERS)
POCO_GADGET_RADIUS=120  # 4 tiles; radius not specified by user.

# ===== src/graphics/smooth132.py =====
class AssetDraw132:
    """2x rasterization for cached UI and terrain assets, not world coordinates."""
    def pt(self,p):return tuple(round(float(v)*2) for v in p)
    def rect(self,s,c,r,width=0,**kw):return draw134.rect(s,c,self.pt(r),width*2,**{k:(v*2 if k.startswith('border_') and v>=0 else v) for k,v in kw.items()})
    def circle(self,s,c,p,r,width=0):return draw134.circle(s,c,self.pt(p),round(r*2),width*2)
    def ellipse(self,s,c,r,width=0):return draw134.ellipse(s,c,self.pt(r),width*2)
    def polygon(self,s,c,pts,width=0):return draw134.polygon(s,c,[self.pt(p) for p in pts],width*2)
    def line(self,s,c,a,b,width=1):return draw134.line(s,c,self.pt(a),self.pt(b),width*2)
    def lines(self,s,c,closed,pts,width=1):return draw134.lines(s,c,closed,[self.pt(p) for p in pts],width*2)
    def arc(self,s,c,r,a,b,width=1):return draw134.arc(s,c,self.pt(r),a,b,width*2)
asset_draw132=AssetDraw132()

def edge_color132(c):
    rgba=tuple(c)
    return rgba[:3] if len(rgba)==3 or len(rgba)==4 and rgba[3]==255 else None

@lru_cache(maxsize=192)
def aa_shape132(kind,w,h,color,width,corner=0):
    # Bounded, reusable 3x edge masks. RGB is constant even at transparent
    # pixels so filtering cannot introduce a dark fringe around a bright ring.
    k=3;surface=pygame.Surface(((w+2)*k,(h+2)*k),pygame.SRCALPHA)
    surface.fill((*color,0));ink=(*color,255)
    r=(k,k,w*k,h*k)
    if kind=='circle':draw134.circle(surface,ink,((w//2+1)*k,(h//2+1)*k),(w//2)*k,width*k)
    elif kind=='ellipse':draw134.ellipse(surface,ink,r,width*k)
    else:draw134.rect(surface,ink,r,width*k,border_radius=corner*k)
    return pygame.transform.smoothscale(surface,(w+2,h+2))

class SmoothDraw132:
    """Antialias visible primitives without touching collision or alpha writes."""
    def enabled(self,s):return not isinstance(s,NativeSurface134) and globals().get('graphics_level',1)!=0 and not (s.get_flags()&pygame.SRCALPHA)
    def circle(self,s,c,center,radius,width=0,**kw):
        r=int(radius);col=edge_color132(c)
        if not self.enabled(s) or kw or col is None or r<2 or r>96 or width<0:
            return draw134.circle(s,c,center,radius,width,**kw)
        x,y=round(center[0]),round(center[1]);w=min(r,int(width))
        if w>=r:w=0
        return s.blit(aa_shape132('circle',2*r,2*r,col,w),(x-r-1,y-r-1))
    def ellipse(self,s,c,rect,width=0):
        r=pygame.Rect(rect);col=edge_color132(c)
        if not self.enabled(s) or col is None or min(r.size)<3 or max(r.size)>192 or r.w*r.h>18000 or width<0:
            return draw134.ellipse(s,c,rect,width)
        return s.blit(aa_shape132('ellipse',r.w,r.h,col,int(width)),(r.x-1,r.y-1))
    def rect(self,s,c,rect,width=0,border_radius=0,**kw):
        r=pygame.Rect(rect);col=edge_color132(c)
        if not self.enabled(s) or col is None or kw or border_radius<=0 or min(r.size)<3 or max(r.size)>200 or r.w*r.h>16000 or width<0:
            return draw134.rect(s,c,rect,width,border_radius=border_radius,**kw)
        return s.blit(aa_shape132('rect',r.w,r.h,col,int(width),min(int(border_radius),r.w//2,r.h//2)),(r.x-1,r.y-1))
    def polygon(self,s,c,points,width=0):
        pts=list(points);result=draw134.polygon(s,c,pts,width)
        if width==0 and len(pts)>=3 and self.enabled(s) and edge_color132(c) is not None:draw134.aalines(s,c,True,pts)
        return result
    def line(self,s,c,start_pos,end_pos,width=1):
        if width==1 and self.enabled(s) and edge_color132(c) is not None:return draw134.aaline(s,c,start_pos,end_pos)
        return draw134.line(s,c,start_pos,end_pos,width)
    def lines(self,s,c,closed,points,width=1):
        if width==1 and self.enabled(s) and edge_color132(c) is not None:return draw134.aalines(s,c,closed,points)
        return draw134.lines(s,c,closed,points,width)
smooth_draw132=SmoothDraw132()

# ===== src/combat/helpers.py =====
def gadget_cooldown(f):return GADGET_COOLDOWNS.get(f.name,(15,15))[f.gadget_choice]*(.85 if has_gear(f,'가젯 쿨타임') else 1.)
def normal_charge(f,amount):f.charge_super(amount*(1.1 if getattr(f,'music_buff',0)>0 else 1))
GADGETS = {
    "셸리": [("빨리 감기", "탄약 전부 재장전, 무적 돌진"), ("집중 사격", "다음 3회 공격 사거리 증가")],
    "엘 프리모": [("수플렉스 보충제", "가까운 적을 잡아 뒤로 던진다"), ("소행성 벨트", "보호막으로 피해를 줄인다")],
    "니타": [("곰 발바닥", "곰 주변의 적을 기절시킨다"), ("가짜 털", "곰을 회복시키고 강하게 만든다")],
    "모티스": [("콤보 스피너", "2000 피해"), ("밤의 제왕", "무적 벽 통과")],
    "보": [("슈퍼 토템", "주변 아군의 궁극기를 충전한다"), ("트립와이어", "설치한 지뢰를 즉시 폭발시킨다")]
}
current_obstacles = []; current_mines = []; current_effects = []; current_totems = []; current_popups = []
def add_popup(pos, text, color=(255, 255, 255)):
    if len(current_popups)<100: current_popups.append(TextPopup(pos, text, color))
def damage_popup128(actor, amount):
    if amount<=0:return
    # Identity-specific, including summons and objectives. Fixed .4s window.
    p=actor.get('_damage_popup128') if isinstance(actor,dict) else getattr(actor,'_damage_popup128',None)
    pos=actor['pos'] if isinstance(actor,dict) else actor.pos
    if p is not None and p.window>1e-8 and p in current_popups:
        p.total+=amount;p.refresh(pos);return
    if len(current_popups)>=100:return
    p=DamagePopup128(pos,amount);current_popups.append(p)
    if isinstance(actor,dict):actor['_damage_popup128']=p
    else:actor._damage_popup128=p

def ammo_capacity(f):return 1 if f.name=='스파크' else 3

def refill_player(f):
    if not f.human or not f.alive or getattr(f,'rebuild_timer',0)>0 or fear_active(f):return False
    f.hp=f.max_hp;f.ammo=ammo_capacity(f);f.reload_timer=0.;f.super_charge=100.;f.hyper_charge=100.;f.gadget_cd=0.;f.gadgets=max(1,f.gadgets)
    return True

def record_healing(source, actual):
    if is_shadow(source):source=source.shadow_owner
    if hasattr(source,'stat_heal'):source.stat_heal+=actual

def heal_fighter(fighter, amount, *, reason=None, source=None):
    if not fighter.alive or getattr(fighter,'pve_robot',False) or (is_shadow(fighter) and reason not in ('lifesteal','shadow_recall')):
        return 0.
    actual = max(0, min(amount*recovery_scale(fighter), fighter.max_hp - fighter.hp)); fighter.hp += actual
    if actual > 0:
        percent = actual / fighter.max_hp * 100; add_popup(fighter.pos, f"+{int(actual)} HP ({percent:.0f}%)", (100, 255, 130))
    if actual>0:
        record_healing(fighter if source is None else source,actual)
    return actual
def add_effect(pos, radius, color=(255, 150, 150), life=0.35, width=4):
    if len(current_effects)<160: current_effects.append(Effect(pos, radius, color, life, width))
def clamp(value, low, high):
    return max(low, min(value, high))
def frame_chance(chance, dt):
    # Preserve the original per-second probability at higher frame rates.
    return 1 - (1 - chance) ** (dt * 60)
def distance(a, b):
    return a.distance_to(b) if isinstance(a, pygame.Vector2) else pygame.Vector2(a).distance_to(b)
def direction(a, b):
    d = pygame.Vector2(b) - pygame.Vector2(a)
    return d.normalize() if d.length_squared() else pygame.Vector2(1, 0)

# ===== src/graphics/text.py =====
@lru_cache(maxsize=512)
def cached_text(font, text, color):
    img=font.render(text, True, color)
    hi=_native_fonts134.get(font)
    if hi is not None:
        physical=hi.render(text,True,color)
        size=tuple(v*RASTER134 for v in img.get_size())
        if min(size)>0:
            if physical.get_size()!=size:physical=pygame.transform.smoothscale(physical,size)
            register_native134(img,physical)
    return img
def draw_text(text, x, y, color=WHITE, font=FONT, center=False):
    image = cached_text(font, str(text), tuple(color)); pos = (int(x), int(y))
    screen.blit(image, image.get_rect(center=pos) if center else pos)
def actor_health_color(actor):
    return (104,236,80) if actor.team==0 else (247,89,92)

def draw_health_bar(x,y,hp,max_hp,width=46,color=(104,236,80),trail=None):
    r=pygame.Rect(int(x-width/2),int(y),width,7)
    smooth_draw132.rect(screen,(18,20,30),r,border_radius=3)
    amount=round((width-4)*clamp(hp/max_hp,0,1))
    if trail is not None:
        delayed=round((width-4)*clamp(trail/max_hp,0,1))
        if delayed>amount:smooth_draw132.rect(screen,(255,213,157),(r.x+2,r.y+2,delayed,3),border_radius=1)
    if amount:
        fill=pygame.Rect(r.x+2,r.y+2,amount,3)
        smooth_draw132.rect(screen,color,fill,border_radius=2)
        if amount>3:smooth_draw132.line(screen,tuple(min(255,c+45) for c in color),(fill.x+1,fill.y),(fill.right-2,fill.y),1)
    if hp>max_hp:
        extra=round((width-4)*min(1,(hp-max_hp)/2000))
        if extra:smooth_draw132.rect(screen,(100,220,255),(r.x+2,r.y+1,extra,2),border_radius=1)
# 브롤러별 공격 범위 미리보기

# ===== src/core/collision.py =====
class ObstacleList(list):
    """Spatial index, invalidated by every in-game terrain removal."""
    def __init__(self, items):
        super().__init__(items); self._index = {}; self.revision=0;self._walls127=[]
    def __setitem__(self, key, value):
        super().__setitem__(key, value); self._invalidate()
    def remove(self, value):
        super().remove(value); self._invalidate()
    def __delitem__(self,key):
        super().__delitem__(key);self._invalidate()
    def append(self,value):
        super().append(value);self._invalidate()
    def extend(self,values):
        super().extend(values);self._invalidate()
    def insert(self,index,value):
        super().insert(index,value);self._invalidate()
    def pop(self,index=-1):
        value=super().pop(index);self._invalidate();return value
    def clear(self):
        super().clear();self._invalidate()
    def __iadd__(self,values):
        super().__iadd__(values);self._invalidate();return self
    def __imul__(self,count):
        super().__imul__(count);self._invalidate();return self
    def _invalidate(self):
        self._index.clear()
        self.revision += 1
    def sort(self, *args, **kwargs):
        super().sort(*args, **kwargs); self._invalidate()
    def reverse(self):
        super().reverse(); self._invalidate()
    def projectile_candidates(self, pos, radius, include_water=False):
        radius=math.ceil(radius)
        key = ('projectile', radius, include_water)
        if key not in self._index:
            grid = {}
            for o in self:
                if o.bush or (o.kind=='water' and not include_water): continue
                r=o.rect.inflate(2*radius+2,2*radius+2) if include_water else o.projectile_rect(radius+1)
                for x in range((r.left-1)//60,(r.right+1)//60+1):
                    for y in range((r.top-1)//60,(r.bottom+1)//60+1):
                        grid.setdefault((x,y),[]).append(o)
            self._index[key]=grid
        return self._index[key].get((int(pos.x)//60,int(pos.y)//60),())
    def sweep_candidates(self, a, b, radius, include_water=False):
        self.projectile_candidates(a,radius,include_water)
        grid=self._index[('projectile',math.ceil(radius),include_water)]
        left,right=math.floor(min(a.x,b.x)/60),math.floor(max(a.x,b.x)/60)
        top,bottom=math.floor(min(a.y,b.y)/60),math.floor(max(a.y,b.y)/60)
        if left==right and top==bottom:
            yield from grid.get((left,top),());return
        seen=set()
        for x in range(left,right+1):
            for y in range(top,bottom+1):
                for o in grid.get((x,y),()):
                    if id(o) not in seen:seen.add(id(o));yield o
    def candidates(self, pos, radius):
        radius=math.ceil(radius)
        if radius not in self._index:
            grid = {}
            for o in self:
                if o.bush: continue
                broad = o.rect.inflate(2*math.ceil(radius)+2, 2*math.ceil(radius)+2)
                # Extra cell at edges handles negative coordinates and Rect truncation.
                for x in range((broad.left-1)//60, (broad.right+1)//60+1):
                    for y in range((broad.top-1)//60, (broad.bottom+1)//60+1):
                        grid.setdefault((x,y), []).append((broad,o.rect))
            self._index[radius] = grid
        return self._index[radius].get((int(pos.x)//60,int(pos.y)//60), ())
def circle_rect_overlap(pos, radius, rect, touching=False):
    # Euclidean distance to the actual wall; no square-corner or extra margin.
    x = clamp(pos.x, rect.left, rect.right); y = clamp(pos.y, rect.top, rect.bottom)
    d2=(pos.x-x)**2+(pos.y-y)**2; r2=radius*radius
    return d2<=r2+1e-9 if touching else d2<r2-1e-9
def movement_radius(actor):
    # PvE giant robots retain their original physical bulk; all brawlers,
    # including big-game giants, and their summons fit a one-tile passage.
    if getattr(actor,'pve_robot',False) and getattr(actor,'kind',None)==3:
        return actor.radius
    return min(actor.radius, ACTOR_MOVE_RADIUS)
def solid_safe_rects(obstacles):
    # Heist safes are damageable objectives, never movement obstacles.
    return ()
def local_move_rects(pos,radius,obstacles):
    candidates=obstacles.candidates(pos,radius) if isinstance(obstacles,ObstacleList) else ((None,o.rect) for o in obstacles if not o.bush)
    for _,rect in candidates:yield rect
    yield from solid_safe_rects(obstacles)
def circle_hits_obstacle(pos, radius, obstacles):
    return any(circle_rect_overlap(pos,radius,r) for r in local_move_rects(pos,radius,obstacles))
def segment_box_entry(a,b,left,top,right,bottom):
    lo,hi=0.,1.
    for origin,delta,mn,mx in ((a.x,b.x-a.x,left,right),(a.y,b.y-a.y,top,bottom)):
        if abs(delta)<1e-12:
            if origin<mn or origin>mx:return None
            continue
        t1,t2=(mn-origin)/delta,(mx-origin)/delta
        lo=max(lo,min(t1,t2));hi=min(hi,max(t1,t2))
        if lo>hi:return None
    return lo
def segment_circle_entry(a,b,cx,cy,radius):
    x,y=a.x-cx,a.y-cy;dx,dy=b.x-a.x,b.y-a.y
    c=x*x+y*y-radius*radius
    if c<=1e-9:return 0.
    aa=dx*dx+dy*dy
    if aa<1e-12:return None
    bb=x*dx+y*dy;disc=bb*bb-aa*c
    if disc<0:return None
    t=(-bb-math.sqrt(disc))/aa
    return t if 0<=t<=1 else None
def swept_circle_rect(a,b,radius,rect):
    # Exact Minkowski sum: two strips and four round corners, rather than
    # the square corners of an inflated pygame.Rect. Return first contact.
    l,t,r,bot=rect.left,rect.top,rect.right,rect.bottom
    if segment_box_entry(a,b,l-radius,t-radius,r+radius,bot+radius) is None:return None
    if radius<=0:return segment_box_entry(a,b,l,t,r,bot)
    if circle_rect_overlap(a,radius,rect,True):return 0.
    hits=[segment_box_entry(a,b,l-radius,t,r+radius,bot),segment_box_entry(a,b,l,t-radius,r,bot+radius)]
    hits.extend(segment_circle_entry(a,b,x,y,radius) for x,y in ((l,t),(r,t),(l,bot),(r,bot)))
    return min((h for h in hits if h is not None),default=None)
def first_wall_hit(a,b,radius,obstacles,block_water=False,steel_only=False):
    # Use the existing spatial index for projectile-sized sweeps, including
    # all cells crossed between frames. Aim rays and movement can share geometry.
    if isinstance(obstacles,ObstacleList) and not block_water:
        candidates=obstacles.sweep_candidates(a,b,radius)
    else:candidates=obstacles
    best=None;wall=None
    for o in candidates:
        if o.bush or (o.kind=='water' and not block_water) or (steel_only and o.kind=='wall'):continue
        # A wide shot may start partly against a wall while its owner is
        # hugging it. Allow it to move away, not shoot deeper into the wall.
        if radius>0 and circle_rect_overlap(a,radius,o.rect,True):
            nx=a.x-clamp(a.x,o.rect.left,o.rect.right);ny=a.y-clamp(a.y,o.rect.top,o.rect.bottom)
            outward=nx*(b.x-a.x)+ny*(b.y-a.y)
            if outward>1e-9 or (outward>=-1e-9 and nx*nx+ny*ny>=radius*radius-1e-9):continue
        t=swept_circle_rect(a,b,radius,o.rect)
        if t is not None and (best is None or t<best):best,wall=t,o
    return best,wall
def valid_position(pos, radius, obstacles, fighters=None, ignore=None):
    if not (
        ARENA.left + radius <= pos.x <= ARENA.right - radius
        and ARENA.top + radius <= pos.y <= ARENA.bottom - radius
    ):
        return False
    if circle_hits_obstacle(pos, radius, obstacles):
        return False
    # Optional occupancy check is for initial placement and safe spawning only.
    # Ordinary movement does not pass actor lists and allows overlaps.
    for fighter in fighters or []:
        if fighter is ignore or not fighter.alive:
            continue
        if distance(pos, fighter.pos) < radius + fighter.radius + 5:
            return False
    return True
def find_free_position(origin, radius, obstacles, fighters=None,
                       ignore=None, max_range=150):
    origin = pygame.Vector2(origin)
    if valid_position(origin, radius, obstacles, fighters, ignore):
        return origin
    for ring in range(1, 9):
        search_radius = ring * 18
        if search_radius > max_range:
            break
        count = max(12, ring * 12); start = random.random() * math.tau
        for i in range(count):
            angle = start + math.tau * i / count
            candidate = origin + pygame.Vector2( math.cos(angle), math.sin(angle) ) * search_radius
            if valid_position(candidate, radius, obstacles, fighters, ignore):
                return candidate
    for _ in range(150):
        candidate = pygame.Vector2( random.randint(math.ceil(ARENA.left + radius), math.floor(ARENA.right - radius)), random.randint(math.ceil(ARENA.top + radius), math.floor(ARENA.bottom - radius)) )
        if valid_position(candidate, radius, obstacles, fighters, ignore):
            return candidate
    return None
def clamp_actor(pos,radius):
    return pygame.Vector2(clamp(pos.x,ARENA.left+radius,ARENA.right-radius),clamp(pos.y,ARENA.top+radius,ARENA.bottom-radius))
def recover_actor_position(pos,radius,obstacles):
    # Only used for an invalid position (spawn, landing, or a corner overlap).
    # Find the nearest local legal point, not a random teleport across the map.
    origin=clamp_actor(pygame.Vector2(pos),radius)
    if not circle_hits_obstacle(origin,radius,obstacles):return origin
    candidates=local_move_rects(origin,radius,obstacles)
    best=None;best_d2=float('inf');pad=radius+.025
    def consider(q):
        nonlocal best,best_d2
        q=clamp_actor(q,radius);d2=q.distance_squared_to(origin)
        if d2<best_d2 and not circle_hits_obstacle(q,radius,obstacles):best,best_d2=q,d2
    for r in candidates:
        if not circle_rect_overlap(origin,radius,r):continue
        near=pygame.Vector2(clamp(origin.x,r.left,r.right),clamp(origin.y,r.top,r.bottom));d=origin-near
        if d.length_squared()>1e-12:consider(near+d.normalize()*pad)
        for q in ((r.left-pad,origin.y),(r.right+pad,origin.y),(origin.x,r.top-pad),(origin.x,r.bottom+pad)):
            consider(pygame.Vector2(q))
    # At a junction several walls may overlap the circle simultaneously.
    for r in (1,2,4,8,12,18,24,32,42,56,72,96,128,160,200):
        if r*r>=best_d2:break
        for i in range(24):consider(origin+pygame.Vector2(r,0).rotate(i*15))
        if best is not None and best_d2<=r*r+1e-8:break
    return best if best is not None else origin
def movement_sweep(a,b,radius,obstacles):
    """First entering contact against walls/water/solid PvE safe. Tangency is free."""
    candidates=obstacles.sweep_candidates(a,b,radius,True) if isinstance(obstacles,ObstacleList) else (o for o in obstacles if not o.bush)
    dx,dy=b.x-a.x,b.y-a.y;best=None;rect=None
    def consider(r):
        nonlocal best,rect
        if max(a.x,b.x)+radius<r.left or min(a.x,b.x)-radius>r.right or max(a.y,b.y)+radius<r.top or min(a.y,b.y)-radius>r.bottom:return
        # A circle already touching a convex wall may move tangentially or away.
        nx=a.x-clamp(a.x,r.left,r.right);ny=a.y-clamp(a.y,r.top,r.bottom)
        if nx*nx+ny*ny>=radius*radius-1e-7 and nx*nx+ny*ny<=radius*radius+1e-7 and nx*dx+ny*dy>=-1e-9:return
        t=swept_circle_rect(a,b,radius,r)
        if t is not None and (best is None or t<best):best,rect=t,r
    for o in candidates:consider(o.rect)
    for r in solid_safe_rects(obstacles):consider(r)
    return best,rect
def first_movement_wall_hit(a,b,radius,obstacles,block_water=True):
    return movement_sweep(a,b,radius,obstacles)
def move_circle(pos,movement,radius,obstacles):
    """Continuous sweep and tangent slide. No large-step tunnelling or radius coupling."""
    pos=clamp_actor(pygame.Vector2(pos),radius);movement=pygame.Vector2(movement)
    if circle_hits_obstacle(pos,radius,obstacles):
        pos=recover_actor_position(pos,radius,obstacles)
        if circle_hits_obstacle(pos,radius,obstacles):return pos
    for _ in range(5):
        target=clamp_actor(pos+movement,radius);delta=target-pos
        length2=delta.length_squared()
        if length2<1e-12:break
        t,wall=movement_sweep(pos,target,radius,obstacles)
        if t is None:
            pos=target;break
        # Stop just outside contact, preserving the unspent tangential motion.
        contact=pos+delta*t
        nx=contact.x-clamp(contact.x,wall.left,wall.right);ny=contact.y-clamp(contact.y,wall.top,wall.bottom)
        normal=pygame.Vector2(nx,ny)
        if normal.length_squared()<1e-12:break
        normal=normal.normalize();pos=pos+delta*max(0.,t-.0001/math.sqrt(length2))
        movement=delta*(1-t);inward=movement.dot(normal)
        if inward<0:movement-=normal*inward
        if movement.length_squared()<1e-12:break
    return pos

# ===== src/graphics/popups.py =====
class TextPopup:
    def update(self, dt):
        self.life -= dt
        self.pos.y -= 35 * dt
        return self.life > 0
    def draw(self):
        alpha = clamp(self.life / self.max_life, 0, 1)
        image = self.image
        image.set_alpha(int(255 * alpha))
        rect = image.get_rect(center=(int(self.pos.x), int(self.pos.y - 25)))
        screen.blit(image, rect)
    def __init__(self, pos, text, color):
        self.pos = pygame.Vector2(pos)
        self.text = text
        self.color = color
        self.life = 0.9
        self.max_life = 0.9
        self.image = outlined_text(SMALL, str(text), tuple(color)).copy()
        nearby = sum((1 for p in current_popups[-12:] if p.life > 0.65 and p.pos.distance_squared_to(self.pos) < 35 ** 2))
        self.pos.x += (0, 12, -12, 24, -24)[nearby % 5]
        self.pos.y -= min(nearby // 5, 2) * 10

class DamagePopup128(TextPopup):
    def __init__(self,pos,amount):
        self.total=amount;self.window=.4;self.pos=pygame.Vector2(pos)
        self.max_life=.9;self.life=.9;self.shown=None;self.refresh(pos)
    def refresh(self,pos):
        self.pos=pygame.Vector2(pos);self.life=self.max_life
        text=str(int(self.total))
        if self.shown!=text:
            self.shown=text;self.image=outlined_text(DAMAGE_FONT128,text,(255,255,255)).copy()
    def update(self,dt):
        self.window=max(0.,self.window-dt)
        return super().update(dt)
    def draw(self):
        self.image.set_alpha(255 if self.life>.35 else int(255*clamp(self.life/.35,0,1)))
        screen.blit(self.image,self.image.get_rect(center=(round(self.pos.x),round(self.pos.y-25))))

# ===== src/core/obstacle.py =====
class Obstacle:
    def __init__(self, rect, bush=False):
        self.rect = pygame.Rect(rect)
        self.bush = bush
        self.kind = 'bush' if bush else 'wall'
        self._inflated = {}
    def projectile_rect(self, radius):
        if radius not in self._inflated:
            self._inflated[radius] = self.rect.inflate(radius * 2, radius * 2)
        return self._inflated[radius]
    def draw(self):
        screen.blit(tile_sprite(self.kind, self.rect.w, self.rect.h), (self.rect.x - 4, self.rect.y - 4))
# Vector art is rasterized at 4x, then cached at the needed output size.

# ===== src/graphics/character_art.py =====
class HDCharacterDraw:
    scale=4
    def rect(self,s,c,r,width=0,**kw):
        return draw134.rect(s,c,self.box(r),width*4,**{k:v*4 if k.startswith('border_') and v>=0 else v for k,v in kw.items()})
    def box(self,r):return tuple(round(v*4) for v in r)
    def point(self,p):return (round(p[0]*4),round(p[1]*4))
    def ellipse(self,s,c,r,width=0):return draw134.ellipse(s,c,self.box(r),width*4)
    def circle(self,s,c,p,r,width=0):return draw134.circle(s,c,self.point(p),round(r*4),width*4)
    def polygon(self,s,c,pts,width=0):return draw134.polygon(s,c,[self.point(p) for p in pts],width*4)
    def line(self,s,c,a,b,width=1):return draw134.line(s,c,self.point(a),self.point(b),width*4)
    def arc(self,s,c,r,a,b,width=1):return draw134.arc(s,c,self.box(r),a,b,width*4)
hd_draw=HDCharacterDraw()
# Cached stylized sprites; collision geometry is unchanged.
@lru_cache(maxsize=48)
def _drawn_character_sprite(name, facing, step, flash, translucent):
    surf = pygame.Surface((256, 256), pygame.SRCALPHA); outline = (35, 28, 45); skin = (240, 188, 130); white = (245, 245, 248)
    black = (20, 18, 26)
    palettes = {
        "셸리": dict(hair=(103, 54, 171), cloth=(72, 126, 214), accent=(250, 205, 64), weapon=(114, 128, 146)),
        "엘 프리모": dict(hair=(50, 120, 228), cloth=(42, 90, 188), accent=(230, 74, 67), weapon=(230, 74, 67)),
        "니타": dict(hair=(162, 63, 49), cloth=(158, 89, 51), accent=(233, 210, 124), weapon=(120, 75, 45)),
        "모티스": dict(hair=(66, 39, 88), cloth=(102, 58, 150), accent=(190, 215, 230), weapon=(150, 112, 74)),
        "보": dict(hair=(220, 170, 68), cloth=(67, 135, 112), accent=(236, 222, 157), weapon=(145, 115, 72)),
        "포코": dict(hair=(45,38,64),cloth=(73,49,87),accent=(250,201,67),weapon=(230,155,65)),
    }
    palettes.update({'발리':dict(hair=(83,61,54),cloth=(112,63,119),accent=(241,211,102),weapon=(141,204,76)), '파이퍼':dict(hair=(250,211,107),cloth=(98,180,241),accent=(253,142,168),weapon=(108,177,233))})
    palettes.update({'미나':dict(hair=(57,37,30),cloth=(245,174,49),accent=(112,221,180),weapon=(244,196,75)), '에드거':dict(hair=(38,33,51),cloth=(52,61,101),accent=(226,225,239),weapon=(134,98,186))})
    if name in ('시리우스','니타','보','미나','셸리','더그','체스터'):return revised_brawler_art(name,facing,step,flash,translucent)
    if name in ('메그','메그 본체'):return meg_art(name,facing,step,flash,translucent)
    pal = palettes[name]
    def rr(rect, color, border=outline, radius=7, inner=4):
        rect = pygame.Rect(rect); hd_draw.rect(surf, border, rect, border_radius=radius); inner_rect = rect.inflate(-inner, -inner)
        hd_draw.rect(surf, color, inner_rect, border_radius=max(2, radius - 2))
    def el(rect, color, border=outline, inner=4):
        rect = pygame.Rect(rect); hd_draw.ellipse(surf, border, rect); inner_rect = rect.inflate(-inner, -inner)
        hd_draw.ellipse(surf, color, inner_rect)
    def poly(points, color, border=outline, width=2):
        hd_draw.polygon(surf, color, points); hd_draw.polygon(surf, border, points, width)
    def line(a, b, color, width=4):
        hd_draw.line(surf, outline, a, b, width + 2); hd_draw.line(surf, color, a, b, width)
    def boots(left_y, right_y):
        rr((17, left_y, 13, 14), (66, 55, 82), radius=5); rr((34, right_y, 13, 14), (66, 55, 82), radius=5)
    def eyes(y=21, glow=False):
        eye_color = (175, 235, 255) if glow else white; hd_draw.ellipse(surf, outline, (23, y, 8, 9))
        hd_draw.ellipse(surf, outline, (33, y, 8, 9)); hd_draw.ellipse(surf, eye_color, (24, y+1, 6, 7))
        hd_draw.ellipse(surf, eye_color, (34, y+1, 6, 7))
        if not glow:
            hd_draw.circle(surf, black, (28, y + 5), 1); hd_draw.circle(surf, black, (38, y + 5), 1)
    boots(44 + step, 44 - step); rr((19, 29, 26, 19), pal['cloth'], radius=8); el((18, 10, 28, 26), skin)
    el((13, 31 + step, 12, 14), skin, inner=3); el((39, 31 - step, 12, 14), skin, inner=3)
    if name == '셸리':
        poly([(8, 16), (18, 5), (41, 4), (51, 15), (46, 28), (16, 28)], pal['hair'])
        poly([(11, 20), (4, 34), (11, 49), (21, 46), (18, 31)], pal['hair']); rr((18, 29, 28, 7), pal['accent'], radius=4)
        rr((40, 30, 18, 10), pal['weapon'], radius=4); rr((51, 31, 10, 8), (75, 87, 103), radius=3)
        line((46, 36), (57, 40), pal['weapon'], 3); eyes(20); hd_draw.arc(surf, outline, (25, 27, 12, 8), 0.1, 3.0, 2)
    elif name == '엘 프리모':
        poly([(16, 12), (24, 5), (40, 5), (48, 12), (46, 28), (18, 28)], pal['hair']); el((23, 19, 18, 12), skin, inner=3)
        rr((10, 31, 14, 16), pal['accent'], radius=8); rr((39, 31, 14, 16), pal['accent'], radius=8); eyes(19)
        hd_draw.arc(surf, outline, (24, 27, 16, 10), math.pi, 2*math.pi, 2)
    elif name == '니타':
        poly([(10, 18), (14, 4), (22, 11), (31, 3), (41, 11), (50, 4), (54, 18), (46, 32), (18, 32)], pal['hair'])
        el((20, 14, 24, 22), skin, inner=4); el((12, 3, 11, 11), pal['hair']); el((41, 3, 11, 11), pal['hair'])
        rr((21, 27, 22, 10), (200, 178, 109), radius=5); eyes(22); hd_draw.circle(surf, outline, (28, 17), 1)
        hd_draw.circle(surf, outline, (36, 17), 1)
    elif name == '모티스':
        rr((20, 1, 22, 15), pal['hair'], radius=3); rr((15, 13, 32, 7), pal['hair'], radius=3)
        poly([(18, 28), (46, 28), (53, 48), (11, 48)], pal['cloth']); line((49, 26), (56, 50), pal['weapon'], 4)
        rr((45, 46, 17, 9), pal['accent'], radius=2); eyes(21); hd_draw.arc(surf, outline, (25, 27, 12, 8), 0.15, 3.0, 2)
    elif name == '포코':
        el((13,7,38,32),(243,232,195)); rr((16,29,32,8),(38,34,53),radius=3)
        for xx in (24,39):
            el((xx-5,17,10,12),(38,34,53),inner=2); hd_draw.circle(surf,(249,104,83),(xx,21),2)
        poly([(30,26),(34,26),(32,30)],(38,34,53)); hd_draw.line(surf,outline,(24,32),(40,32),2)
        for xx in (27,32,37):hd_draw.line(surf,outline,(xx,30),(xx,34),1)
        el((3,2,58,18),(49,41,67)); rr((17,0,30,13),(49,41,67),radius=6); hd_draw.line(surf,(248,183,49),(17,10),(46,10),3)
        el((13,34,28,23),(227,155,58)); el((23,40,10,10),(66,40,40),inner=2)
        line((32,44),(54,29),(209,147,75),5); rr((50,25,10,8),(228,174,91),radius=3)
    elif name == '발리':
        rr((17,8,30,26),(146,159,167),radius=8);rr((15,3,34,12),pal['hair'],radius=4);rr((10,12,44,5),pal['hair'],radius=2)
        el((24,17,15,14),(246,215,92));hd_draw.circle(surf,outline,(32,24),3)
        rr((24,30,17,7),(243,235,210),radius=3);poly([(24,34),(31,38),(39,34),(39,40),(31,37),(24,40)],(215,67,61))
        rr((44,28,12,19),pal['weapon'],radius=3);rr((47,23,6,8),(240,204,105),radius=2)
    elif name == '파이퍼':
        el((14,3,36,31),pal['hair']);el((21,13,26,24),skin);eyes(21)
        poly([(20,33),(44,33),(54,51),(10,51)],pal['cloth']);rr((23,29,18,8),pal['accent'],radius=4)
        line((42,39),(58,19),pal['weapon'],4);poly([(42,22),(53,9),(62,18),(61,24)],pal['weapon']);hd_draw.circle(surf,pal['accent'],(39,9),5)
    elif name == '미나':
        el((10,3,44,28),pal['hair']);el((16,12,32,25),skin);eyes(21)
        rr((16,8,34,6),pal['accent'],radius=3);el((5,3,14,14),pal['hair']);el((45,3,14,14),pal['hair'])
        rr((18,34,28,11),pal['cloth']);el((43,32,18,18),pal['weapon']);el((48,37,8,8),pal['cloth'],inner=2)
    elif name == '에드거':
        el((12,3,40,32),pal['hair']);el((20,13,28,24),skin);eyes(21)
        poly([(13,13),(25,3),(48,5),(52,21),(36,16),(24,30),(17,23)],pal['hair'])
        rr((17,27,33,12),pal['accent']);poly([(16,31),(8,43),(3,53),(15,56),(28,38)],pal['weapon']);poly([(45,32),(57,37),(62,50),(53,55),(40,39)],pal['weapon'])
    elif name == '보':
        poly([(14, 21), (9, 5), (23, 12), (31, 2), (39, 12), (53, 5), (48, 21), (31, 11)], pal['hair'])
        rr((18, 12, 28, 7), pal['accent'], radius=4); line((9, 34), (18, 45), pal['weapon'], 3)
        line((47, 33), (58, 20), pal['weapon'], 3); hd_draw.arc(surf, outline, (45, 13, 15, 35), -1.2, 1.2, 3)
        rr((16, 26, 12, 5), (220, 205, 155), radius=2); rr((35, 26, 12, 5), (220, 205, 155), radius=2); eyes(21)
    # Shared costume accents, with each character's own silhouette retained.
    if name == '미나':
        for x in (15,49):
            hd_draw.circle(surf,outline,(x,12),7);hd_draw.circle(surf,(162,63,49),(x,12),5)
        rr((17,8,30,6),(112,221,180),radius=3,inner=2)
        rr((20,26,24,8),(204,183,113),radius=4,inner=2)
    elif name == '니타':
        rr((18,8,28,5),(112,221,180),radius=3,inner=2)
        for x in (15,49):hd_draw.circle(surf,(112,221,180),(x,31),3)
    rr((20, 39, 24, 8), (52, 62, 82), radius=4)
    if facing < 0:
        surf = pygame.transform.flip(surf, True, False)
    if flash:
        surf.fill((80, 80, 80, 0), special_flags=pygame.BLEND_RGBA_ADD)
    if translucent:
        surf.set_alpha(170)
    return surf
# Optional external character artwork (use images you have permission to use).
# Place transparent PNG files in the sprites directory next to this script.
from pathlib import Path as SpritePath
SPRITE_DIR = SpritePath(__file__).resolve().parent / 'sprites'
SPRITE_NAMES = {'셸리': 'shelly', '모티스': 'mortis', '보': 'bo', '니타': 'nita', '엘 프리모': 'el_primo', '포코':'poco','발리':'barley','파이퍼':'piper','미나':'mina','에드거':'edgar','메그':'meg_mech','메그 본체':'meg_pilot'}
@lru_cache(maxsize=64)
def _external_sprite(name, step):
    stem = SPRITE_NAMES.get(name)
    if not stem:
        return None
    # Optional walk frames: <name>_left_step.png and <name>_right_step.png.
    suffix = '_left_step' if step < 0 else '_right_step' if step > 0 else ''
    candidates = [SPRITE_DIR / (stem + suffix + '.png'), SPRITE_DIR / (stem + '.png')]
    for path in dict.fromkeys(candidates):
        try:
            image = pygame.image.load(str(path)).convert_alpha(); bounds = image.get_bounding_rect(min_alpha=8)
            if not bounds.width or not bounds.height:
                continue
            image = image.subsurface(bounds); scale = min(232 / image.get_width(), 224 / image.get_height())
            size = (max(1, round(image.get_width()*scale)), max(1, round(image.get_height()*scale)))
            image = pygame.transform.smoothscale(image, size); canvas = pygame.Surface((256, 256), pygame.SRCALPHA)
            canvas.blit(image, image.get_rect(midbottom=(128, 228 + 4*(step if not suffix or path.name == stem + '.png' else 0))))
            return canvas
        except (OSError, pygame.error):
            continue
    return None
@lru_cache(maxsize=160)
def character_art_hd(name,facing,step,flash):
    if name.startswith('서지') or name=='데미안':return new_art127(name,facing,step,flash)
    if name=='스파크':return volt_art(facing,step,flash)
    if name=='체스터':return revised_brawler_art(name,facing,step,flash,False)
    if name in ('스타 노바','스타 노바 변신'):return starnova_art(name,facing,step,flash,False)
    original=_external_sprite(name,step)
    if original is None:return _drawn_character_sprite(name,facing,step,flash,False)
    sprite=pygame.transform.flip(original,True,False) if facing<0 else original.copy()
    if flash:sprite.fill((80,80,80,0),special_flags=pygame.BLEND_RGBA_ADD)
    return sprite
@lru_cache(maxsize=320)
def character_sprite(name,facing,step,flash,translucent):
    sprite=native_scale134(character_art_hd(name,facing,step,flash),(64,64))
    if translucent:
        sprite.set_alpha(170)
        if sprite in _native_assets134:_native_assets134[sprite].set_alpha(170)
    return sprite
# Hypercharge body tint: cached frames, with the original transparency intact.
def purple_tint(sprite):
    result=sprite.copy()
    for y in range(result.get_height()):
        for x in range(result.get_width()):
            r,g,b,a=sprite.get_at((x,y))
            if a:
                light=(r*54+g*183+b*19)//256
                result.set_at((x,y),(min(255,24+light*210//255),min(255,8+light*120//255),min(255,40+light*215//255),a))
    return result
@lru_cache(maxsize=320)
def hyper_character_sprite(name,facing,step,flash,translucent):
    source=character_sprite(name,facing,step,flash,translucent);result=purple_tint(source)
    hi=purple_tint(native_image134(source))
    if translucent:hi.set_alpha(170)
    return register_native134(result,hi)
@lru_cache(maxsize=6)
def hyper_bat_sprite(frame,facing):
    return purple_tint(bat_sprite(frame,facing))

# ===== src/components/float_status.py =====
class FloatStatus:
    """Friendly Nova field: lift, freely fly, then descend for exactly 0.5 s."""
    HEIGHT = 48.0
    RISE = .16
    LAND = .5
    def __init__(self):
        self.phase = 'ground'
        self.height = 0.0
        self.elapsed = 0.0
        self.start_height = 0.0
        self.last_safe = None
    @property
    def active(self):
        return self.phase != 'ground'
    def step(self, actor, dt, fields, obstacles):
        if not actor.alive or getattr(actor,"rebuild_timer",0)>0:
            self.__init__()
            return
        if valid_position(actor.pos, movement_radius(actor), obstacles):
            self.last_safe = actor.pos.copy()
        inside = any(field.alive and field.team == actor.team and
                     actor.pos.distance_squared_to(field.pos) <= field.aura_radius**2
                     for field in fields)
        if inside and (self.active or not (actor.jump_timer or actor.jump_landing_pending or actor.lift_timer)):
            if self.phase != 'air':
                self.phase = 'air'
                self.elapsed = 0.0
                self.start_height = self.height
                cancel_for_float(actor)
            self.elapsed += dt
            t = min(1., self.elapsed / self.RISE)
            self.height = self.start_height + (self.HEIGHT - self.start_height) * (t*t*(3-2*t))
        elif self.active:
            if self.phase != 'landing':
                self.phase = 'landing'
                self.elapsed = 0.0
                self.start_height = self.height
            self.elapsed = min(self.LAND, self.elapsed + dt)
            t = self.elapsed / self.LAND
            self.height = self.start_height * (1 - t*t*(3-2*t))
            if self.elapsed >= self.LAND - 1e-9:
                if not valid_position(actor.pos, movement_radius(actor), obstacles):
                    p = recover_actor_position(actor.pos, movement_radius(actor), obstacles)
                    if not valid_position(p, movement_radius(actor), obstacles):
                        p = self.last_safe
                    if p is None or not valid_position(p, movement_radius(actor), obstacles):
                        p = find_free_position(actor.pos, movement_radius(actor), obstacles, max_range=200)
                    if p is None:
                        # No legal landing spot: stay airborne until one exists.
                        self.height = 1.
                        return
                    actor.pos = p.copy()
                self.phase = 'ground'
                self.height = 0.0
                self.elapsed = 0.0


def is_floating(actor):
    status = getattr(actor, 'float_status', None)
    return status is not None and status.active


def cancel_for_float(actor):
    # No residual queued attacks or ground-based dashes while floating.
    actor.knockback_timer = actor.dash_timer = actor.dash_damage = 0.
    actor.el_combo_hits = 0
    actor.bo_shots.clear()
    for name in ('mina_pending', 'meg_pending', 'nova_pending'):
        if hasattr(actor, name): setattr(actor, name, None)
    for name in ('mortis_left', 'mina_dash_left', 'nova_dash_left'):
        if hasattr(actor, name): setattr(actor, name, 0.)
    for name in ('edgar_punches', 'meg_burst'):
        queue = getattr(actor, name, None)
        if queue is not None: queue.clear()
    if hasattr(actor, 'mortis_bat'): actor.mortis_bat = False
    drop_knocked_ball(actor)


def tick_float_statuses(fighters, dt, obstacles):
    fields = tuple(f for f in current_totems if isinstance(f, StarNovaField) and f.alive)
    for actor in fighters:
        if not hasattr(actor, 'float_status'): actor.float_status = FloatStatus()
        if fields or actor.float_status.active:
            actor.float_status.step(actor, dt, fields, obstacles)


def draw_float_shadow(actor):
    h = actor.float_status.height
    if h <= 0: return
    x, y = actor.pos
    smooth_draw132.ellipse(screen, (39, 37, 66), (x-23, y+5, 46, 15))
    for i in range(3):
        yy = y - h*(i+1)/4
        smooth_draw132.circle(screen, (248, 202, 255), (round(x), round(yy)), 2)


def draw_float_aura(actor):
    h = actor.float_status.height
    if h <= 0: return
    x, y = actor.pos.x, actor.pos.y - h
    smooth_draw132.ellipse(screen, (248, 199, 255), (x-25, y+5, 50, 15), 2)
    phase = pygame.time.get_ticks() * .004
    for i in range(3):
        a = phase + i*math.tau/3
        p = pygame.Vector2(x+math.cos(a)*23, y-13+math.sin(a)*8)
        smooth_draw132.line(screen, (255, 247, 215), p+(-3,0), p+(3,0), 2)
        smooth_draw132.line(screen, (255, 247, 215), p+(0,-3), p+(0,3), 2)

# ===== src/components/health_base.py =====
class CombatHealth:
    """Common health and charge operations inherited by all playable fighters."""
    def _core_charge_super(self, amount):
        amount *= charge_scale(self)
        self.super_charge = min(100, self.super_charge + amount)
        if self.alive and (self.hyper_timer <= 0 or self.name in ('서지','데미안')) and (self.name in HYPER):
            self.hyper_charge = min(100.0, self.hyper_charge + amount * HYPER[self.name][1])
            if self.hyper_charge > 100 - 1e-07:
                self.hyper_charge = 100.0
    def _core_hurt(self, damage, attacker=None):
        if not self.alive or self.invulnerable_timer > 0 or self.jump_timer > 0 or self.jump_landing_pending:
            return 0
        original_damage = damage
        if self.shield_timer > 0:
            damage *= 0.65
            reduced = original_damage - damage
            if reduced > 0:
                add_popup(self.pos, f'보호막 -{int(reduced)} (35%)', (100, 210, 255))
        actual_damage = min(self.hp, damage)
        self.hp -= actual_damage
        if actual_damage >= 1:
            damage_popup128(self,actual_damage)
            self.flash_until = pygame.time.get_ticks() + 110
            self._impact_time120 = pygame.time.get_ticks()
        self.heal_delay = 3.0
        if self.hp <= 0:
            if self.name == '메그' and self.meg_mech:
                meg_break(self, attacker)
            else:
                self.hp = 0
                self.alive = False
                if getattr(self,'revive_status',None) is not None:self.revive_status.begin(self)
        return actual_damage

# ===== src/components/movement.py =====
class FighterMovement:
    """Fighter behavior component; shared engine state is resolved at build time."""
    def _core_move(self, dx, dy, dt, obstacles):
        if not self.alive or self.stun_timer > 0 or self.jump_timer > 0 or (getattr(self, 'mortis_left', 0) > 0):
            return
        if self.knockback_timer > 0:
            if getattr(self,'_damian_stun_wall127',False):return apply_knockback(self,dt,obstacles)
            drop_knocked_ball(self)
            move = self.knockback_vector * self.knockback_speed * dt * knockback_scale(self)
            self.pos = move_circle(self.pos, move, movement_radius(self), obstacles)
            self.knockback_timer = max(0, self.knockback_timer - dt)
            return
        movement = pygame.Vector2(dx, dy)
        if self.dash_timer > 0:
            if self.dash_vector.length_squared():
                movement = self.dash_vector.normalize()
            speed = 520
        else:
            if movement.length_squared() == 0:
                return
            movement = movement.normalize()
            speed = self.speed * (1.2 if hyper_on(self) else 1) * (1.25 if getattr(self, 'rush', 0) > 0 else 1) * (1.15 if getattr(self, 'band_speed', 0) > 0 else 1)
            speed += CHESTER_SPEED_BUFF if getattr(self,'chester_buff',None)==0 else 0.
            speed *= edgar_speed(self)
            if has_gear(self, '속도') and any((r.collidepoint(self.pos) for r in bush_rects(obstacles))):
                speed *= 1.15
            speed *= slow_scale(self,min(syrup_factor(self), getattr(self, 'slow_factor', 0.45) if getattr(self, 'slow_timer', 0) > 0 else 1.0))
        self.pos = move_circle(self.pos, movement * fixed_speed(self,speed) * dt, movement_radius(self), obstacles)
    def start_dash(self, target, power):
        self.dash_hits.clear()
        self.dash_damage = 0
        self.dash_vector = direction(self.pos, target)
        self.dash_timer = power / 520
    def _move5(self, dx, dy, dt, obstacles):
        old = self.pos.copy()
        self._core_move(dx, dy, dt, obstacles)
        self.velocity5 = (self.pos - old) / max(0.001, dt)
        if self.velocity5.length_squared() > 1:
            self.facing5 = self.velocity5.normalize()
    def _move63(self, dx, dy, dt, obstacles):
        if self.lift_timer > 0:
            return
        if self.name == '메그' and self.meg_pending and (self.meg_pending[1] == 'mount') and (self.knockback_timer <= 0):
            return
        if self.root_timer > 0 and self.knockback_timer <= 0:
            return
        if self.name == '미나' and self.mina_dash_left > 0 and (self.knockback_timer <= 0) and (not blocked63(self)):
            return
        return self._move5(dx, dy, dt, obstacles)
    def _move74(self, dx, dy, dt, obstacles):
        # The player must still be pushed while the Spark super stuns them.
        if (getattr(self,'spark_stun_left',0)>0 or getattr(self,'_damian_stun_wall127',False) or getattr(self,'_damian_ring_air127',0)>0) and self.knockback_timer>0:
            return apply_knockback(self,dt,obstacles)
        if getattr(self,'spark_root_left',0)>0 and self.knockback_timer<=0:return
        if is_floating(self):
            self.knockback_timer = 0.0
            d = pygame.Vector2(dx, dy)
            old = self.pos.copy()
            if d.length_squared():
                speed = fixed_speed(self,(self.speed+(CHESTER_SPEED_BUFF if getattr(self,'chester_buff',None)==0 else 0.)) * (1.2 if hyper_on(self) else 1.0))
                self.pos = clamp_actor(self.pos + d.normalize() * speed * dt, movement_radius(self))
            self.velocity5 = (self.pos - old) / max(0.001, dt)
            if self.velocity5.length_squared() > 1:
                self.facing5 = self.velocity5.normalize()
            return
        return self._move63(dx, dy, dt, obstacles)
    def move(self, dx, dy, dt, obstacles):
        if self.lift_timer > 0 or self.rebuild_timer>0 or fear_active(self) or getattr(self,"_storm_steering",False):
            return
        obstacles=actor_terrain127(self,obstacles)
        if self.big_brawler:
            base=self.speed;self.speed+=BIG_SPEED_BONUS
            try:return self._move74(dx,dy,dt,obstacles)
            finally:self.speed=base
        return self._move74(dx, dy, dt, obstacles)

# ===== src/components/damage_charge.py =====
class FighterDamageCharge:
    """Fighter behavior component; shared engine state is resolved at build time."""
    def _hurt4(self, damage, attacker=None):
        was = self.alive
        actual = self._core_hurt(damage, attacker)
        if actual:
            self.reveal = 1.5
        if self.name == '셸리' and self.star == 1 and self.alive and actual and (self.hp <= self.max_hp * 0.4) and (self.band_cd <= 0):
            heal_fighter(self, 2340)
            self.band_cd = 15
            self.band_speed = 3.0
        if was and (not self.alive) and (attacker is not None) and (getattr(attacker, 'name', None) == '모티스') and (attacker.star == 0) and isinstance(self, Fighter) and (self.name in NAMES) and (self.team != attacker.team) and not revive_pending(self) and not is_shadow(self):
            heal_fighter(attacker, attacker.max_hp * 0.2)
        if was and (not self.alive):
            add_effect(self.pos, 45, self.color, 0.45, 5)
        return actual
    def _balance_hurt(self, damage, attacker=None):
        actual = self._hurt4(damage, attacker)
        if self.name in ('엘 프리모','데미안'):
            self.charge_super(actual / 300)
        return actual
    def _charge(self, amount):
        if any((isinstance(t, Totem) and t.alive and (t.team == self.team) and (distance(t.pos, self.pos) <= t.range) for t in current_totems)):
            amount *= 1.5
        self._core_charge_super(amount)
    def _hurt5(self, damage, attacker=None):
        global shake_until, blue_star_holder, blue_star_team
        alive = self.alive
        actual = self._balance_hurt(damage, attacker)
        if attacker is not None and attacker is not self:
            credit=attacker.shadow_owner if is_shadow(attacker) else attacker
            credit.stat_damage = getattr(credit, 'stat_damage', 0) + actual
        if self.human and actual >= 1200:
            shake_until = pygame.time.get_ticks() + 180
        if alive and (not self.alive) and not is_shadow(self) and not revive_pending(self):
            if is_shadow(attacker):attacker=attacker.shadow_owner
            if self is blue_star_holder:
                blue_star_holder = attacker if attacker is not None and attacker.alive else None
                blue_star_team = blue_star_holder.team if blue_star_holder is not None else None
            self.stat_deaths += 1
            add_effect(self.pos, 42, (255, 235, 170), 0.4, 5)
            debris(self.pos)
            if attacker is not None and attacker is not self:
                attacker.stat_kills = getattr(attacker, 'stat_kills', 0) + 1
                if attacker.name=='체스터' and attacker.gadget_choice==1 and self.name in NAMES and self.team!=attacker.team and not getattr(self,'pve_robot',False):attacker.gadget_cd=max(0.,attacker.gadget_cd-8.5)
                attacker.bounty = min(7, getattr(attacker, 'bounty', 2) + 1)
        return actual
    def _hurt53(self, damage, attacker=None):
        if self.name == '모티스' and self.star == 1 and self.long_dash and (self.mortis_left > 0) and (not self.mortis_bat):
            damage *= 0.65
        if self.name == '엘 프리모' and self.star == 1 and (self.rush > 0):
            damage *= 0.85
        alive = self.alive
        actual = self._hurt5(damage, attacker)
        if alive and (not self.alive):
            self.hyper_timer = 0
            self.extra_shield = 0
            self.extra_shield_time = 0
            self.ghost_path = None
            if self.soul_bonus:
                self.max_hp -= self.soul_bonus
                self.soul_bonus = 0
            self.band_speed = 0
            self.nita_reload = 0
            self.long_dash = False
            if attacker is not None and attacker.alive and (attacker.name == '모티스') and (attacker.star == 0) and (self.name in NAMES) and (self.team != attacker.team) and not revive_pending(self) and not is_shadow(self):
                attacker.soul_bonus += 500
                attacker.max_hp += 500
                heal_fighter(attacker, 500)
        return actual
    def _hurt54(self, damage, attacker=None):
        if self.alive and self.invulnerable_timer <= 0 and (self.jump_timer <= 0) and (not self.jump_landing_pending):
            damage = absorb_shield(self, damage * (0.95 if hyper_on(self) else 1.0))
            if damage > 0 and getattr(self, 'gear_shield', 0) > 0:
                absorbed = min(damage, self.gear_shield)
                self.gear_shield -= absorbed
                damage -= absorbed
                self.heal_delay = 3.0
                self.gear_shield_hit = True
            if damage <= 0:
                return 0
        return self._hurt53(damage, attacker)
    def _hurt63(self, damage, attacker=None):
        if self.lift_timer > 0:
            return 0
        if self.name == '메그' and self.meg_force > 0:
            damage *= 0.7
        was = self.alive
        actual = self._hurt54(damage, attacker)
        if not self.alive:self.piper_homing=False;self.piper_jump_boost=False
        if was and (not self.alive):
            if not revive_pending(self):self.revive_status.clear()
            reset_new_state(self)
            self.chester_life_id=getattr(self,'chester_life_id',0)+1;clear_candy_status(self);reset_chester(self)
            self.edgar_punches.clear()
            if attacker is not None and attacker.alive and (attacker.name == '에드거') and (attacker.star == 1) and (self.name in NAMES) and (self.team != attacker.team) and not revive_pending(self) and not is_shadow(self):
                heal_fighter(attacker, attacker.max_hp * 0.2)
        return actual
    def _charge63(self, amount):
        if self.name == '에드거' and edgar_rage(self):
            amount *= 2.5
        return self._charge(amount)
    def _hurt68(self, damage, attacker=None):
        was = self.alive
        self.gear_shield_hit=False
        actual=self._hurt63(damage,attacker)
        reveal_gear_hit(self,attacker,actual if actual>0 else 1 if self.gear_shield_hit else 0)
        hit_fx68(self, actual, was)
        return actual
    def _hurt74(self, damage, attacker=None):
        if is_floating(self):
            return 0
        return self._hurt68(damage, attacker)
    def charge_super(self, amount):
        if not is_shadow(self):return self._charge63(amount)
    def hurt(self, damage, attacker=None):
        if self.lift_timer > 0 or damage<=0:
            return 0
        if self.name=='서지' and getattr(self,'surge_shield',0)>0 and self.alive and self.invulnerable_timer<=0 and self.jump_timer<=0 and not self.jump_landing_pending and not is_floating(self):
            damage*=.5;self.surge_shield=0.;self.ammo=min(ammo_capacity(self),self.ammo+1);self.gadget_cd=max(0.,self.gadget_cd-6.6)
        return self._hurt74(damage*attack_scale(attacker), attacker)

# ===== src/components/visuals.py =====
class FighterVisuals:
    """Fighter behavior component; shared engine state is resolved at build time."""
    def _draw_pose(self):
        team_color = DUO_COLORS[self.team] if active_mode == '듀오 쇼다운' else BLUE if self.team == 0 else RED
        ground = (int(self.pos.x), int(self.pos.y))
        p = (ground[0], int(self.pos.y - self.jump_height))
        prev = getattr(self, '_visual_pos', self.pos)
        delta = self.pos - prev
        facing = getattr(self, '_visual_facing', 1)
        if abs(delta.x) > 0.15:
            facing = 1 if delta.x > 0 else -1
        if pygame.time.get_ticks() < getattr(self, 'anim_until', 0) and abs(self.anim_dir.x) > 0.1:
            facing = 1 if self.anim_dir.x > 0 else -1
        self._visual_facing = facing
        self._visual_pos = self.pos.copy()
        moving=getattr(self,'_actual_vel68',delta).length_squared()>4
        now=pygame.time.get_ticks()
        step=(1 if now//110%2 else -1) if moving else 0
        if not self.jump_height:
            p=(p[0],p[1]-round(abs(math.sin(now*.018))*3 if moving else (1+math.sin(now*.005))*1.2))
        smooth_draw132.ellipse(screen, (35, 48, 48), (ground[0] - 20, ground[1] + 5, 40, 15))
        smooth_draw132.ellipse(screen, team_color, (ground[0] - 19, ground[1] + 3, 38, 14), 3)
        return p, facing, step
    def _core_draw(self):
        if not self.alive:
            return
        p, facing, step = self._draw_pose()
        if self.name == '모티스' and getattr(self, 'mortis_bat', False) and (self.mortis_left > 0):
            sprite_fn = hyper_bat_sprite if hyper_on(self) else bat_sprite
            sprite = sprite_fn(pygame.time.get_ticks() // 95 % 3, facing)
            screen.blit(sprite, (p[0] - 32, p[1] - 49))
        else:
            sprite_fn = hyper_character_sprite if hyper_on(self) else character_sprite
            sprite = sprite_fn('서지:'+str(self.surge_stage) if self.name=='서지' else '메그 본체' if self.name == '메그' and (not self.meg_mech) else self.name, facing, step, getattr(self, 'flash_until', 0) > pygame.time.get_ticks(), False)
            blit_fighter_sprite(self,sprite,p,43)
        if getattr(self, 'slow_timer', 0) > 0:
            smooth_draw132.ellipse(screen, (80, 170, 255), (p[0] - 22, p[1] - 36, 44, 49), 2)
        if self.name == '셸리' and getattr(self, 'star', -1) == 1:
            smooth_draw132.rect(screen, (90, 220, 120), (p[0] - 18, p[1] + 17, int(36 * (1 - self.band_cd / 15)), 3))
        ui_text(int(self.hp), p[0], p[1] - 62, WHITE, SMALL, True)
        draw_ammo_ui(p[0] - 24, p[1] - 44, self, 14, 5, 2)
        if self.super_charge >= 100 and sirius_ready(self):
            smooth_draw132.circle(screen, YELLOW, p, self.radius + 7, 3)
        if self.hyper_charge>=100 and not hyper_on(self):
            draw134.arc(screen,PURPLE,(p[0]-self.radius-11,p[1]-self.radius-11,2*self.radius+22,2*self.radius+22),.25,math.pi-.25,3)
        if self.reveal<=0 and any(r.collidepoint(self.pos) for r in bush_rects(current_obstacles)):
            smooth_draw132.ellipse(screen,(125,216,139),(p[0]-18,p[1]+9,36,8),2)
        if self.human:
            smooth_draw132.circle(screen, YELLOW, p, self.radius, 2)
        if self.shield_timer > 0:
            smooth_draw132.circle(screen, (100, 220, 255), p, self.radius + 7, 2)
        if self.invulnerable_timer > 0 or self.jump_timer > 0 or self.jump_landing_pending:
            smooth_draw132.circle(screen, (255, 255, 255), p, self.radius + 9, 3)
        if self.burn_timer > 0:
            phase=pygame.time.get_ticks()*.019
            for i in range(3 if graphics_level else 1):
                fx=p[0]+round(math.sin(phase+i*2.1)*12);fy=p[1]-round((phase*5+i*9)%30-15)
                smooth_draw132.circle(screen,(255,105,25),(fx,fy),3+i)
            smooth_draw132.circle(screen, (255, 175, 45), p, self.radius + 5, 2)
        draw_health_bar(self.pos.x, self.pos.y - self.jump_height - 51, self.hp, self.max_hp,color=actor_health_color(self), trail=health_trail120(self))
        label = ('메그 · 메카' if self.meg_mech else '메그 · 본체') if self.name == '메그' else self.name
        draw_text(label, self.pos.x, self.pos.y - self.jump_height + 28, WHITE, SMALL, True)
    def _draw41(self):
        if not self.alive:
            return
        if self.super_charge >= 100:
            smooth_draw132.circle(screen, (255, 210, 60), self.pos, 25 + int(3 * math.sin(pygame.time.get_ticks() / 100)), 2)
        self._core_draw()
        if pygame.time.get_ticks() < getattr(self, 'anim_until', 0) and not (self.name=='데미안' and not self.anim_super and not getattr(self,'_damian_last_kick129',False)):
            d = self.anim_dir
            p = self.pos + pygame.Vector2(0, -12 - self.jump_height)
            color = YELLOW if self.anim_super else BRAWLERS[self.name]['color']
            if self.name == '셸리':
                for a in (-15, 0, 15):
                    smooth_draw132.line(screen, color, p + d.rotate(a) * 15, p + d.rotate(a) * 34, 4)
            elif self.name == '보':
                smooth_draw132.line(screen, color, p, p + d * 38, 3)
            elif self.name == '니타':
                smooth_draw132.circle(screen, color, p + d * 25, 15, 4)
            else:
                smooth_draw132.line(screen, color, p + d * 10, p + d * 32, 8)
    def _draw5(self):
        if not self.alive:
            return
        self._draw41()
        x, y = (self.pos.x, self.pos.y - self.jump_height)
        angle = round(math.degrees(math.atan2(self.facing5.y, self.facing5.x)) / 45) * 45
        d = pygame.Vector2(1, 0).rotate(angle)
        smooth_draw132.line(screen, (220, 235, 250), self.pos + d * 18, self.pos + d * 23, 2)
        if self.gadget_cd <= 0:
            smooth_draw132.circle(screen, (75, 250, 125), (int(x + 22), int(y + 10)), 4)
        if self.name == '모티스':
            limit = 2.5 if self.star == 1 else 4.5
            ratio = min(1, self.mortis_idle / limit)
            smooth_draw132.rect(screen, (42, 36, 52), (x - 23, y - 39, 46, 4))
            smooth_draw132.rect(screen, YELLOW, (x - 23, y - 39, 46 * ratio, 4))
            if ratio >= 1:
                smooth_draw132.circle(screen, (255, 223, 95), (int(x + 16), int(y - 12)), 4)
        if self.human and profile['brawlers'][self.name]['skin']:
            smooth_draw132.ellipse(screen, (190, 115, 255), (x - 24, self.pos.y + 1, 48, 18), 3)
        if active_mode == '바운티':
            draw_text('★' * self.bounty, x, y - 78, YELLOW, SMALL, True)
        if active_mode == '듀오 쇼다운':
            draw_text(f'{self.team + 1}팀', x, y + 42, DUO_COLORS[self.team], SMALL, True)
        if pygame.time.get_ticks() < getattr(self, 'pin_until', 0):
            smooth_draw132.circle(screen, WHITE, (int(x + 30), int(y - 43)), 15)
            draw_text(':)', x + 30, y - 43, BLACK, SMALL, True)
    def _draw_poco(self):
        if not self.alive:
            return
        if self.name == '포코':
            radius = POCO_GADGET_RADIUS * 1.2 if self.poco_protect > 0 else POCO_GADGET_RADIUS if self.poco_field > 0 else 0
            if radius:
                smooth_draw132.circle(screen, (106, 235, 146), self.pos, int(radius), 2)
        self._draw5()
        if self.music_buff > 0:
            smooth_draw132.circle(screen, (255, 217, 79), self.pos, self.radius + 4, 2)
        if self.silence_timer > 0:
            draw_text('침묵', self.pos.x, self.pos.y - 78, (255, 170, 240), SMALL, True)
    def _draw53(self):
        self._draw_poco()
        if self.alive and (self.band_speed > 0 or self.nita_reload > 0 or (self.name == '엘 프리모' and self.star == 1 and (self.rush > 0))):
            smooth_draw132.ellipse(screen, (120, 230, 255), (self.pos.x - 21, self.pos.y + 4, 42, 13), 2)
    def _draw54(self):
        if self.alive and hyper_on(self):
            smooth_draw132.ellipse(screen, PURPLE, (self.pos.x - 26, self.pos.y + 2, 52, 19), 4)
        self._draw53()
        if self.alive and self.extra_shield > 0:
            smooth_draw132.circle(screen, (130, 220, 255), self.pos, self.radius + 9, 2)
            draw_text(f'+{int(self.extra_shield)}', self.pos.x + 32, self.pos.y - 26, (130, 220, 255), SMALL, True)
    def _draw_fighter6(self):
        self._draw54()
        if not self.alive:
            return
        now = pygame.time.get_ticks()
        x = int(self.pos.x)
        y = int(self.pos.y - self.jump_height)
        if hyper_on(self) and graphics_level:
            for i in range(2 if graphics_level == 1 else 4):
                a = now * 0.006 + i * math.tau / (2 if graphics_level == 1 else 4)
                p = self.pos + pygame.Vector2(math.cos(a) * 29, math.sin(a) * 13 + 7)
                smooth_draw132.lines(screen, (220, 160, 255), False, [p + (-3, -6), p + (2, -1), p + (-2, 2), p + (3, 7)], 2)
        if self.stun_timer > 0:
            for i in range(3):
                a = now * 0.008 + i * math.tau / 3
                px = x + math.cos(a) * 15
                py = y - 73 + math.sin(a) * 4
                smooth_draw132.polygon(screen, YELLOW, [(px + math.cos(j * math.pi / 5 - math.pi / 2) * (5 if j % 2 == 0 else 2), py + math.sin(j * math.pi / 5 - math.pi / 2) * (5 if j % 2 == 0 else 2)) for j in range(10)])
        if getattr(self, 'silence_timer', 0) > 0:
            smooth_draw132.circle(screen, (248, 112, 120), (x + 25, y - 64), 9, 2)
            smooth_draw132.line(screen, (248, 112, 120), (x + 19, y - 70), (x + 31, y - 58), 3)
        if getattr(self, 'extra_shield', 0) > 0:
            smooth_draw132.rect(screen, (38, 65, 80), (x - 23, y - 54, 46, 3))
            smooth_draw132.rect(screen, (98, 218, 255), (x - 23, y - 54, max(1, round(46 * min(1, self.extra_shield / 4200))), 3))
    def _draw61(self):
        self._draw_fighter6()
        if self.alive and getattr(self, 'piper_homing', False):
            smooth_draw132.circle(screen, (87, 250, 126), (self.pos.x + 25, self.pos.y - 48 - self.jump_height), 6, 2)
        if self.alive and syrup_factor(self) < 1:
            smooth_draw132.ellipse(screen, (204, 142, 239), (self.pos.x - 20, self.pos.y + 3, 40, 14), 2)
    def _draw63(self):
        if not self.alive:
            return self._draw61()
        self._draw61()
        if self.root_timer > 0:
            smooth_draw132.circle(screen, (108, 221, 208), self.pos, self.radius + 7, 3)
        if self.name == '메그':
            if self.meg_force > 0:
                smooth_draw132.circle(screen, (107, 210, 255), self.pos, self.radius + 8, 3)
            if self.meg_heal > 0:
                smooth_draw132.circle(screen, (103, 228, 137), self.pos, round(MEG_HEAL_R), 2)
            if self.meg_pending and self.meg_pending[1] == 'mount':
                smooth_draw132.circle(screen, YELLOW, self.pos, round(20 + 24 * (1 - self.meg_pending[0])), 3)
        if self.name == '미나':
            if self.mina_combo > 0:
                smooth_draw132.rect(screen, (56, 42, 34), (self.pos.x - 24, self.pos.y - 73, 48, 5), border_radius=2)
                smooth_draw132.rect(screen, YELLOW, (self.pos.x - 23, self.pos.y - 72, round(46 * self.mina_combo / 1.35), 3))
                ui_text(str(self.mina_stage + 1), self.pos.x + 32, self.pos.y - 61, YELLOW, SMALL, True)
            if self.mina_ready:
                smooth_draw132.circle(screen, (80, 246, 120), (self.pos.x + 25, self.pos.y - 48), 6, 2)
        elif self.name == '에드거':
            if edgar_rage(self):
                smooth_draw132.ellipse(screen, (255, 74, 87), (self.pos.x - 25, self.pos.y - 35 - self.jump_height, 50, 55), 3)
            if self.edgar_cc > 0:
                smooth_draw132.circle(screen, (105, 228, 255), self.pos, self.radius + 11, 2)
    def _draw67(self):
        self._draw63()
        if self.alive and active_mode == '젬 그랩' and (self.gems > 0):
            x, y = (round(self.pos.x), round(self.pos.y - self.jump_height) - 94)
            smooth_draw132.polygon(screen, (43, 23, 74), [(x - 25, y), (x - 18, y - 9), (x - 9, y - 9), (x - 3, y), (x - 14, y + 11)])
            smooth_draw132.polygon(screen, (199, 109, 255), [(x - 22, y), (x - 17, y - 6), (x - 10, y - 6), (x - 6, y), (x - 14, y + 7)])
            ui_text(self.gems, x + 3, y, (244, 195, 255), FONT, True)
        if self.alive and getattr(self, 'gear_shield', 0) > 0:
            x, y = (round(self.pos.x), round(self.pos.y - self.jump_height))
            smooth_draw132.rect(screen, (33, 48, 77), (x - 24, y - 58, 48, 4), border_radius=2)
            smooth_draw132.rect(screen, (113, 190, 255), (x - 23, y - 57, max(1, round(46 * self.gear_shield / 900)), 2), border_radius=1)
    def _draw74(self):
        return self._draw67()
    def draw(self):
        if self.alive and self.lift_timer > 0:
            old = self.jump_height
            try:
                self.jump_height = lift_height(self)
                self._draw74()
                draw_lift_ring(self.pos, self.jump_height)
            finally:
                self.jump_height = old
            return
        CombatVisuals.actor(self)
        if self.alive and self.revive_status.mark>0:draw_hotdog(self.pos+pygame.Vector2(0,-81-self.jump_height),0,12)
        if self.revive_status.link_active(self):smooth_draw132.circle(screen,(196,122,255),self.pos,self.radius+9,2)
        if is_shadow(self):
            draw_shadow_unit(self);return
        if not is_floating(self):
            return self._draw74()
        old = self.jump_height
        try:
            draw_float_shadow(self)
            self.jump_height = old + self.float_status.height
            self._draw74()
            draw_float_aura(self)
        finally:
            self.jump_height = old

# ===== src/components/lifecycle.py =====
class FighterLifecycle:
    """Fighter behavior component; shared engine state is resolved at build time."""
    def _core_update(self, dt, projectiles=None):
        if not self.alive:
            return
        if getattr(self,'_damian_ring_air127',0)>0:self._damian_ring_air127=max(0.,self._damian_ring_air127-dt)
        self.heal_delay = max(0, self.heal_delay - dt)
        if not is_shadow(self) and not getattr(self,"big_brawler",False) and self.heal_delay == 0 and self.burn_timer <= 0 and (self.hp < self.max_hp):
            self.regen_tick = getattr(self, 'regen_tick', 0) + dt
            if self.regen_tick >= 1 - 1e-09:
                self.regen_tick = max(0.0, self.regen_tick - 1)
                old_hp=self.hp
                self.hp = min(self.max_hp, self.hp + self.max_hp * (0.195 if has_gear(self, '회복') else 0.13))
                record_healing(self,self.hp-old_hp)
        else:
            self.regen_tick = 1.0
        self.attack_cooldown = max(0, self.attack_cooldown - dt)
        if projectiles is not None:
            for shot in self.bo_shots[:]:
                shot[0] -= dt
                if shot[0] <= 0:
                    projectiles.append(bo_arrow(self, shot[1], shot[2], shot[3]))
                    self.bo_shots.remove(shot)
        self.gadget_timer = max(0, self.gadget_timer - dt)
        self.shield_timer = max(0, self.shield_timer - dt)
        self.respawn_protection = max(0., self.respawn_protection - dt)
        self.invulnerable_timer = max(self.respawn_protection, self.invulnerable_timer - dt)
        self.stun_timer = max(0, self.stun_timer - dt)
        if self.jump_timer > 0:
            self.jump_timer = max(0, self.jump_timer - dt)
            progress = 1 - self.jump_timer / self.jump_duration
            progress = clamp(progress, 0, 1)
            self.pos = self.jump_start.lerp(self.jump_end, progress)
            self.jump_height = math.sin(progress * math.pi) * 85
            self.jump_trail_timer -= dt
            if self.jump_trail_timer <= 0:
                add_effect(self.pos, 13, (255, 170, 75), 0.22, 3)
                self.jump_trail_timer = 0.08
            if self.jump_timer <= 0:
                self.pos = pygame.Vector2(self.jump_end)
                self.jump_height = 0
                self.jump_landing_pending = True
        else:
            self.jump_height = 0
        if self.burn_timer > 0:
            self.burn_timer = max(0, self.burn_timer - dt)
            self.burn_tick_timer -= dt
            while self.burn_tick_timer <= 0 and self.burn_timer >= 0:
                if not self.alive:
                    break
                dot_hurt127(self,450,self.burn_source)
                add_effect(self.pos, 24, (255, 105, 35), 0.3, 3)
                self.burn_tick_timer += 1.0
                if self.burn_timer <= 0:
                    break
        if self.ammo < ammo_capacity(self):
            self.reload_timer += dt * (1.3 if getattr(self,"surge_power",0)>0 else 1.) * (2.5 if getattr(self,'chester_buff',None)==2 else 1.) * getattr(self, 'edgar_reload_factor', 1.0) * (1.25 if poco_reload_active(self) else 1) * (1.25 if getattr(self, 'nita_reload', 0) > 0 else 1)
            period = meg_reload(self)
            if self.reload_timer + 1e-09 >= period:
                self.ammo += 1
                self.reload_timer = max(0.0, self.reload_timer - period) if self.name in ('파이퍼', '미나', '에드거', '메그') and self.ammo < ammo_capacity(self) else 0
        if self.dash_timer > 0:
            self.dash_timer -= dt
    def _core_resolve_super_landing(self, fighters, bears):
        if not self.jump_landing_pending:
            return
        self.jump_landing_pending = False
        damage = 1920 * (1.05 if self.hyper_jump else 1) * getattr(self, 'gear_jump_damage', 1.0)
        melee_objectives(self, self.pos, self.pos, 90, damage)
        if self.star==0:
            for o in active_objectives:
                if is_enemy_safe(self,o) and objective_area_contains(self.pos,90,o):apply_safe_burn(o,self,4.)
        if self.star == 1:
            self.rush = 3
        current_obstacles[:] = [o for o in current_obstacles if o.bush or getattr(o, 'kind', 'wall') in ('water', 'steel') or distance(o.rect.center, self.pos) > 90]
        add_effect(self.pos, 90, (255, 115, 35), 0.65, 7)
        add_effect(self.pos, 95, (255, 210, 75), 0.45, 4)
        add_popup(self.pos, '화염 충격!', (255, 145, 45))
        damage_devices_area(self,self.pos,90,damage)
        for enemy in fighters + bears:
            if not enemy.alive or enemy.team == self.team:
                continue
            d = distance(self.pos, enemy.pos)
            if d <= 90 + enemy.radius:
                if enemy.hurt(damage, self) > 0:
                    self.charge_super(25.2)
                if self.star == 0 and (not poco_immune(enemy)):
                    enemy.burn_timer = 4.0
                    enemy.burn_tick_timer = 1.0
                    enemy.burn_source = self
                push = direction(enemy.pos, self.pos) if self.hyper_jump else direction(self.pos, enemy.pos)
                enemy.knockback_vector = push
                enemy.knockback_timer = min(78, d) / 420 if self.hyper_jump else 78 / 420
                enemy.knockback_speed = 420
                add_effect(enemy.pos, 32, (255, 120, 35), 0.45, 4)
                add_popup(enemy.pos, '화상!', (255, 130, 40))
    def process_combo(self, dt, fighters, bears):
        if self.name != '엘 프리모':
            self.el_combo_hits = 0
            return
        if self.el_combo_hits <= 0 or not self.alive or self.jump_timer > 0 or (self.stun_timer > 0) or (getattr(self, 'lift_timer', 0) > 0):
            return
        barriers = active_windmills(fighters)
        self.el_combo_timer -= dt
        while self.el_combo_hits > 0 and self.el_combo_timer <= 0:
            d = self.el_combo_direction
            side = pygame.Vector2(-d.y, d.x)
            length = self.attack_range * (1.25 if self.hyper_combo else 1)
            width = 75 if self.hyper_combo else 60
            damage = self.damage / 4 * (1.05 if self.hyper_combo else 1) * getattr(self, 'gear_combo_damage', 1.0)
            add_primo_attack_effect(self.pos, d, length, width, self.hyper_combo)
            for enemy in fighters + bears:
                if not enemy.alive or enemy.team == self.team:
                    continue
                offset = enemy.pos - self.pos
                forward = offset.dot(d)
                sideways = abs(offset.dot(side))
                if -enemy.radius <= forward <= length + enemy.radius and sideways <= width / 2 + enemy.radius:
                    if not wall_blocks(self.pos, enemy.pos, current_obstacles):
                        if windmill_blocks_path(self.team, self.pos, enemy.pos, 0.0, barriers):
                            continue
                        if enemy.hurt(damage, self) > 0:
                            normal_charge(self, 9.5)
                            if not poco_immune(enemy):
                                if self.star == 0 and enemy.burn_timer > 0:
                                    enemy.burn_timer = 4.0
                                elif self.hyper_combo:
                                    if enemy.burn_timer <= 0:
                                        enemy.burn_tick_timer = 1.0
                                    enemy.burn_timer = max(enemy.burn_timer, 2.0)
                                    enemy.burn_source = self
            melee_objectives(self, self.pos, self.pos + d * length, width / 2, damage)
            for o in active_objectives:
                if not is_enemy_safe(self,o) or objective_entry(self.pos,self.pos+d*length,o,width/2) is None or wall_blocks(self.pos,o['pos'],current_obstacles):continue
                if self.star==0 and o.get('burn_left',0)>0:apply_safe_burn(o,self,4.)
                elif self.hyper_combo:apply_safe_burn(o,self,2.)
            self.el_combo_hits -= 1
            self.el_combo_timer += 0.65 / 3
    def _update4(self, dt, projectiles=None):
        for attr in ('gadget_cd', 'reveal', 'slow_timer', 'band_cd'):
            setattr(self, attr, max(0, getattr(self, attr) - dt))
        self._core_update(dt, projectiles)
        if self.name == '모티스':
            self.mortis_idle += dt
            self.attack_range = 140.1 if self.mortis_idle >= (2.5 if self.star == 1 else 4.5) else 80.1
            if not self.alive:
                self.mortis_left = 0
                self.mortis_bat = False
                self.mortis_idle = 0
    def _balance_update(self, dt, shots=None):
        self._update4(dt, shots)
        self.rush = max(0, self.rush - dt)
        self.deflect = max(0, self.deflect - dt)
    def _update5(self, dt, shots=None):
        self._balance_update(dt, shots)
    def _update53(self, dt, shots=None):
        self.band_speed = max(0, self.band_speed - dt)
        self.nita_reload = max(0, self.nita_reload - dt)
        return self._update5(dt, shots)
    def _update54(self, dt, shots=None):
        self.hyper_timer = max(0.0, self.hyper_timer - dt)
        self.hyper_timer = 0.0 if self.hyper_timer < 1e-07 else self.hyper_timer
        tick_shield(self, dt)
        return self._update53(dt, shots)
    def _landing61(self, fighters, bears):
        if self.name != '파이퍼':
            return self._core_resolve_super_landing(fighters, bears)
        if not self.jump_landing_pending:
            return
        self.jump_landing_pending = False
        if getattr(self, 'piper_jump_boost', False):
            destroy_area(self.pos, 90, current_obstacles)
            add_effect(self.pos, 90, PURPLE, 0.5, 6)
            for e in fighters + bears:
                if e.alive and e.team != self.team and area_contains(self.pos, 90, e.pos, e.radius):
                    push_enemy(self, e, self.pos, 120)
        if not valid_position(self.pos, movement_radius(self), current_obstacles):
            free = find_free_position(self.pos, movement_radius(self), current_obstacles, None, None, 180)
            self.pos = free if free is not None else self.jump_start.copy()
        self.piper_jump_boost = False
    def _update63(self, dt, shots=None):
        if not self.alive:
            return self._update54(dt, shots)
        if self.name == '메그' and self.meg_pending and meg_cc(self):
            self.meg_pending = None
        for k in ('windmill', 'root_timer', 'edgar_speed_timer', 'edgar_gadget_speed', 'edgar_cc'):
            remaining = getattr(self, k) - dt
            setattr(self, k, remaining if remaining > 1e-09 else 0.0)
        if self.windmill <= 0:
            self.windmill_pos = None
        if self.lift_timer > 0:
            tick_lift(self, dt)
        if self.name == '에드거' and not is_shadow(self):
            if not hyper_on(self):
                self.edgar_rage_flag = False
            active = min(dt, self.hyper_timer)
            rage = active if edgar_rage(self) else 0.0
            self.edgar_reload_factor = 1.0 + 0.5 * rage / max(dt, 1e-09)
            amount = 3.33 * (dt + 1.5 * rage)
            self.super_charge = min(100.0, self.super_charge + amount*charge_scale(self))
            if dt > active:
                self.hyper_charge = min(100.0, self.hyper_charge + 3.33 * (dt - active) * 0.33*charge_scale(self))
        self._update54(dt, shots)
        if not self.alive:
            return
        if self.name == '메그':
            meg_tick(self, dt, shots)
        if self.name == '미나':
            self.mina_combo = max(0.0, self.mina_combo - dt)
            if self.mina_combo <= 1e-07:
                self.mina_stage = 0
                self.attack_range = 240.0
            if self.mina_dash_left > 0:
                if blocked63(self) or self.knockback_timer > 0 or self.root_timer > 0:
                    self.mina_dash_left = 0.0
                else:
                    step = min(self.mina_dash_left, 360 * dt)
                    before = self.pos.copy()
                    self.pos = move_circle(self.pos, self.mina_dash_dir * step, movement_radius(self), current_obstacles)
                    self.mina_dash_left = max(0.0, self.mina_dash_left - step)
                    if self.pos.distance_squared_to(before) < step * step * 0.1:
                        self.mina_dash_left = 0.0
            if self.mina_pending is not None and shots is not None:
                if blocked63(self):
                    self.mina_pending = None
                else:
                    self.mina_pending[0] -= dt
                    if self.mina_pending[0] <= 1e-07:
                        _, heading, stage, damage, heal, boost = self.mina_pending
                        self.mina_pending = None
                        spawn_mina_attack(self, heading, stage, damage, heal, boost, shots)
        elif self.name == '에드거' and shots is not None and self.edgar_punches:
            if blocked63(self):
                self.edgar_punches.clear()
            else:
                pending = []
                for delay, shot in self.edgar_punches:
                    delay -= dt
                    if delay <= 1e-07:
                        shot.pos = self.pos.copy()
                        shot.rays[0]['p'] = shot.pos.copy()
                        shots.append(shot)
                    else:
                        pending.append([delay, shot])
                self.edgar_punches = pending
    def _landing63(self, fighters, bears):
        if self.name != '에드거':
            return self._landing61(fighters, bears)
        if not self.jump_landing_pending:
            return
        self.jump_landing_pending = False
        kind = self.edgar_jump_kind
        boost = self.edgar_jump_boost
        self.edgar_jump_kind = None
        self.edgar_jump_boost = False
        if not valid_position(self.pos, movement_radius(self), current_obstacles):
            self.pos = nearby_landing(self, self.pos, 110.0, current_obstacles) or self.jump_start.copy()
        if kind == 'super':
            self.edgar_speed_timer = 2.5
        if kind and self.star == 0:
            add_effect(self.pos, 90, (208, 160, 255) if boost else (255, 193, 95), 0.4, 5)
            for e in (*fighters, *bears):
                if e.alive and e.team != self.team and area_contains(self.pos, 90, e.pos, e.radius):
                    damage = (2980 if self.pos.distance_squared_to(e.pos) <= (self.radius + e.radius) ** 2 else 1490) * (1.05 if boost else 1.0) * getattr(self, 'gear_jump_damage', 1.0)
                    if e.hurt(damage, self) > 0:
                        self.charge_super(25.0)
            damage_devices_area(self,self.pos,90,1490 * (1.05 if boost else 1.0) * getattr(self, "gear_jump_damage", 1.0))
            for o in active_objectives:
                if objective_area_contains(self.pos, 90,o):
                    area_objective(self, o, 1490 * (1.05 if boost else 1.0) * getattr(self, 'gear_jump_damage', 1.0))
    def _update67(self, dt, shots=None):
        full = self.alive and self.hp >= self.max_hp
        self._update63(dt, shots)
        tick_gear_reveal(self, dt)
        if self.alive and full and (self.hp >= self.max_hp) and has_gear(self, '보호막') and (self.gear_shield < 900):
            self.gear_shield = min(900.0, self.gear_shield + 90.0 * dt)
    def _update74(self, dt, shots=None):
        return self._update67(dt, shots)
    def resolve_super_landing(self, fighters, bears):
        if self.jump_landing_pending and self.name in ('엘 프리모','에드거','파이퍼'):
            CombatVisuals.landing(self)
        return self._landing63(fighters, bears)
    def update(self, dt, shots=None):
        if self.rebuild_timer>0:
            self.rebuild_timer=max(0.,self.rebuild_timer-dt);self.invulnerable_timer=self.rebuild_timer+2.
            if self.rebuild_timer<=1e-8:
                self.rebuild_timer=0.;self.invulnerable_timer=self.respawn_protection=2.;add_effect(self.pos,48,(155,235,255),.4,4)
            return
        if self.big_brawler:self.stun_timer=min(BIG_STUN_CAP,self.stun_timer)
        return self._update74(dt, shots)

# ===== src/components/abilities.py =====
class FighterAbilities:
    """Fighter behavior component; shared engine state is resolved at build time."""
    def melee_attack(self, target, fighters, bears, reach, angle_range, damage):
        aim = direction(self.pos, target)
        for enemy in fighters + bears:
            if not enemy.alive or enemy.team == self.team:
                continue
            offset = enemy.pos - self.pos
            d = offset.length()
            if d <= reach and d > 0:
                if aim.dot(offset.normalize()) > math.cos(angle_range):
                    enemy.hurt(damage, self)
    def _prepare_attack(self, target):
        if not self.alive or self.attack_cooldown > 1e-09 or self.jump_timer > 0 or (self.stun_timer > 0):
            return
        if self.ammo <= 0:
            return
        self.heal_delay = 3.0
        d = direction(self.pos, target)
        angle = math.atan2(d.y, d.x)
        return d, angle
    def _core_attack(self, target, projectiles, fighters, bears):
        prepared = self._prepare_attack(target)
        if prepared is None:
            return
        d, angle = prepared
    def _prepare_super(self, target):
        if not self.alive or self.super_charge < 100 or self.jump_timer > 0 or (self.stun_timer > 0):
            return
        self.super_charge = 0
        self.heal_delay = 3.0
        d = direction(self.pos, target)
        angle = math.atan2(d.y, d.x)
        return d, angle
    def _core_use_super(self, target, projectiles, fighters, bears):
        prepared = self._prepare_super(target)
        if prepared is None:
            return
        d, angle = prepared
    def _prepare_gadget(self, fighters=None):
        if not self.alive or self.gadgets <= 0 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        fighters = fighters or []
        choice = self.gadget_choice
        enemies = [f for f in fighters if f.alive and f.team != self.team]
        return fighters, choice, enemies
    def _core_use_gadget(self, target, bears, fighters=None):
        prepared = self._prepare_gadget(fighters)
        if prepared is None:
            return
        fighters, choice, enemies = prepared
        self.gadgets -= 1
    def _attack4(self, target, projectiles, fighters, bears):
        if not normal_attack_ready(self):
            return
        self.reveal = 1.5
        result = self._core_attack(target, projectiles, fighters, bears)
        return result
    def _super4(self, target, projectiles, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        self.reveal = 1.5
        return self._core_use_super(target, projectiles, fighters, bears)
    def _gadget4(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        if self.gadgets <= 0:
            return
        self.gadget_cd = gadget_cooldown(self)
        return self._core_use_gadget(target, bears, fighters)
    def _balance_super(self, target, shots, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.stun_timer > 0:
            return
        return self._super4(target, shots, fighters, bears)
    def _balance_gadget(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        n = self.name
        k = self.gadget_choice
        enemies = [e for e in fighters or [] if e.alive and e.team != self.team]
        if n in ('셸리', '모티스'):
            return self._gadget4(target, bears, fighters)
        if n == '니타':
            owned = [b for b in bears if b.alive and b.owner is self]
            if not owned:
                return
            self.gadget_cd = gadget_cooldown(self)
            for b in owned:
                if k == 0:
                    b.paw_delay = 1
                    b.paw_boost = True
                else:
                    b.fur = 3
                    b.bear_invulnerable = 0.5
                    self.invulnerable_timer = max(self.invulnerable_timer, 0.5)
        elif n == '엘 프리모':
            self.gadget_cd = gadget_cooldown(self)
            if k == 1:
                self.deflect = 1
            else:
                d = direction(self.pos, target)
                self.start_dash(target, 80.1)
                for e in enemies:
                    offset = e.pos - self.pos
                    if 0 <= offset.dot(d) <= 80.1 + e.radius and abs(offset.cross(d)) <= self.radius + e.radius and (not wall_blocks(self.pos, e.pos, current_obstacles)):
                        e.pos = find_free_position(self.pos - d * 60, movement_radius(e), current_obstacles, fighters, e, 100) or e.pos
                        add_effect(e.pos, 60, (255, 155, 65), 0.35, 4)
                        for victim in (fighters or []) + bears:
                            if victim.alive and victim.team != self.team and (distance(victim.pos, e.pos) <= 60 + victim.radius):
                                victim.hurt(1000, self)
        elif n == '보':
            self.gadget_cd = gadget_cooldown(self)
            if k == 0:
                current_totems.append(Totem(self.pos, self.team, self))
                current_totems[-1].range = 240
            else:
                for m in current_mines:
                    if m.owner is self and (not getattr(m, 'flight', 0) > 0):
                        m.trigger = 1.15
                        m.explosion_radius = 90
    def _attack41(self, target, *args):
        before = self.ammo
        result = self._attack4(target, *args)
        if self.ammo < before:
            animate(self, target)
        return result
    def _super41(self, target, *args):
        before = self.super_charge
        result = self._balance_super(target, *args)
        if before >= 100 and self.super_charge < 100:
            animate(self, target, True)
        return result
    def _super5(self, target, *args):
        global shake_until
        before = self.super_charge
        self._super41(target, *args)
        if before >= 100 and self.super_charge < 100:
            shake_until = pygame.time.get_ticks() + 220
    def _attack_poco(self, target, shots, fighters, bears):
        clear_poco_status(self)
        if not normal_attack_ready(self):
            return
        return self._attack41(target, shots, fighters, bears)
    def _super_poco(self, target, shots, fighters, bears):
        clear_poco_status(self)
        if not self.alive or self.stun_timer > 0 or self.jump_timer > 0 or (self.silence_timer > 0) or (self.super_charge < 100):
            return
        return self._super5(target, shots, fighters, bears)
    def _gadget_poco(self, target, bears, fighters=None):
        clear_poco_status(self)
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0) or (self.silence_timer > 0):
            return
        return self._balance_gadget(target, bears, fighters)
    def _attack53(self, target, shots, fighters, bears):
        previous = self.reveal
        result = self._attack_poco(target, shots, fighters, bears)
        hide_bo_attack(self, previous)
        return result
    def _super53(self, target, shots, fighters, bears):
        before = self.super_charge
        previous = self.reveal
        old_bear = None
        result = self._super_poco(target, shots, fighters, bears)
        if before >= 100 and self.super_charge < 100:
            hide_bo_attack(self, previous)
        return result
    def _attack54(self, target, shots, fighters, bears):
        before = self.ammo
        result = self._attack53(target, shots, fighters, bears)
        return result
    def _super54(self, target, shots, fighters, bears):
        before = len(shots)
        result = self._super53(target, shots, fighters, bears)
        return result
    def _attack61(self, target, shots, fighters, bears):
        return self._attack54(target, shots, fighters, bears)
    def _super61(self, target, shots, fighters, bears):
        return self._super54(target, shots, fighters, bears)
    def _gadget61(self, target, bears, fighters=None):
        return self._gadget_poco(target, bears, fighters)
    def _attack63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        return self._attack61(target, shots, fighters, bears)
    def _super63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        return self._super61(target, shots, fighters, bears)
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0:
            return
        return self._gadget61(target, bears, fighters)
    def _attack74(self, target, shots, fighters, bears):
        if is_floating(self):
            return
        return self._attack63(target, shots, fighters, bears)
    def _super74(self, target, shots, fighters, bears):
        if is_floating(self):
            return
        return self._super63(target, shots, fighters, bears)
    def _gadget74(self, target, bears, fighters=None):
        if is_floating(self):
            return
        return self._gadget63(target, bears, fighters)
    def attack(self, target, shots, fighters, bears):
        if self.lift_timer > 0 or self.rebuild_timer>0 or fear_active(self):
            return
        if getattr(self,'_brain131',False) and difficulty==0 and normal_attack_ready(self):
            if not ai_action_ready131(self,'attack'):return
            target=easy_aim131(self,target)
            old=(self.ammo,self.attack_cooldown)
            result=self._attack74(target,shots,fighters,bears)
            if (self.ammo,self.attack_cooldown)!=old:
                delay=max(0.,self.attack_cooldown);ai_wait131(self,'attack',delay+.28,delay+.52)
            return result
        return self._attack74(target, shots, fighters, bears)
    def use_gadget(self, target, bears, fighters=None):
        if self.lift_timer > 0 or is_shadow(self) or self.rebuild_timer>0 or fear_active(self):
            return
        if getattr(self,'_brain131',False) and difficulty==0 and self.gadget_cd<=0:
            if not ai_action_ready131(self,'gadget'):return
            ai_wait131(self,'gadget',.65,1.1)
        return self._gadget74(target, bears, fighters)
    def use_super(self, target, shots, fighters, bears):
        if self.lift_timer > 0 or is_shadow(self) or self.rebuild_timer>0 or fear_active(self):
            return
        if getattr(self,'_brain131',False) and difficulty==0 and self.super_charge>=100:
            if not ai_action_ready131(self,'super'):return
            ai_wait131(self,'super',.55,.95)
        return self._super74(target,shots,fighters,bears)

# ===== src/components/fighter.py =====
class Fighter(FighterMovement, FighterDamageCharge, FighterVisuals, FighterLifecycle, FighterAbilities, CombatHealth):
    """Actor assembled from focused behavior mixins."""
    def __init__(self, x, y, team, name, human=False):
        self.hyper_charge = 0.0
        self.hyper_timer = 0.0
        self.hyper_cycle = 0
        self.hyper_combo = False
        self.hyper_dash = False
        self.hyper_jump = False
        self.ghost_path = None
        self.extra_shield = 0.0
        self.extra_shield_time = 0.0
        self.extra_shield_rate = 0.0
        self.float_status = FloatStatus()
        self.revive_status = ReviveStatus()
        data = BRAWLERS[name]
        self.pos = pygame.Vector2(x, y)
        self.team = team
        self.name = name
        self.human = human
        self.attack_range = data['range']
        self.max_hp = data['hp']
        self.damage = data['damage']
        self.hp = self.max_hp
        self.speed = data['speed'] * 0.6
        self.color = data['color']
        self.radius = 17
        self.rebuild_timer=0.;self.big_brawler=False
        self.alive = True
        self.ammo = ammo_capacity(self)
        self.reload_timer = 0
        self.attack_cooldown = 0
        self.super_charge = 0
        self.gadgets = 2
        self.dash_vector = pygame.Vector2()
        self.dash_timer = 0
        self.cubes = 0
        self.gadget_timer = 0
        self.shield_timer = 0
        self.invulnerable_timer = 0
        self.respawn_protection = 0.0
        self.bo_shots = []
        self.gems = 0
        self.gadget_choice = 0
        self.stun_timer = 0
        self.ai_path = []
        self.ai_path_timer = 0
        self.ai_goal = pygame.Vector2(self.pos)
        self.heal_delay = 0
        self.dash_hits = set()
        self.dash_damage = 0
        self.el_combo_hits = 0
        self.el_combo_timer = 0
        self.el_combo_direction = pygame.Vector2(1, 0)
        self.jump_start = pygame.Vector2(self.pos)
        self.jump_end = pygame.Vector2(self.pos)
        self.jump_timer = 0
        self.jump_duration = 0.65
        self.jump_height = 0
        self.jump_landing_pending = False
        self.jump_trail_timer = 0
        self.burn_timer = 0
        self.burn_tick_timer = 0
        self.burn_source = None
        self.knockback_vector = pygame.Vector2()
        self.knockback_timer = 0
        self.knockback_speed = 420
        self.gadget_cd = 0
        self.reveal = 0
        self.star = star_choice if self.human else random.randrange(2)
        self.slow_timer = 0
        self.band_cd = 0
        if self.name == '모티스':
            self.mortis_idle = 0
            self.mortis_left = 0
            self.mortis_bat = False
            self.mortis_hits = set()
            self.mortis_dir = pygame.Vector2()
            self.mortis_speed = 270
        self.rush = 0
        self.deflect = 0
        self.slow_factor = 0.45
        self.stat_damage = 0
        self.stat_heal = 0
        self.stat_kills = 0
        self.stat_deaths = 0
        self.stat_start = pygame.time.get_ticks()
        self.bounty = 2
        self.velocity5 = pygame.Vector2()
        self.facing5 = pygame.Vector2(1, 0)
        self.show_stats = False
        self.base_damage = self.damage
        reset_poco_status(self)
        self.band_speed = 0.0
        self.nita_reload = 0.0
        self.long_dash = False
        self.soul_bonus = 0
        reset_new_state(self)
        self.edgar_punches = []
        set_gears(self, profile['brawlers'][self.name]['gears'] if self.human else ())
        if self.name == '스타 노바':
            reset_star_nova(self)
            self.attack_range = 170.1
            self.color = (255, 211, 92)

# ===== src/combat/projectile.py =====
def shelly_knockback_duration(travel):
    # Full force through the first tile, falling linearly to 20% at max range.
    return .18*(1.-.8*clamp((travel-30.)/(230.1-30.),0.,1.))

class Projectile:
    def __init__(self, owner, pos, angle, speed, damage, color, radius=6, life=1.5, pierce=False, max_range=None):
        self.owner = owner
        self.team = owner.team
        self.pos = pygame.Vector2(pos)
        self.launch_pos = self.pos.copy()
        self.vel = pygame.Vector2(math.cos(angle), math.sin(angle)) * speed
        self.damage = damage
        self.color = color
        self.radius = radius
        self.life = life
        self.pierce = pierce
        self.hit_targets = set()
        self.explosion_radius = 30
        self.speed_value = speed
        self.fire_group = None
        self.fire_done = False
        self.return_enabled = False
        self.returning = False
        if max_range is not None and speed > 0:
            self.life = min(self.life, max_range / speed)
        self.focused = owner.name == '셸리' and owner.gadget_timer > 0 and (color != YELLOW)
    def _core_update(self, dt, obstacles, fighters, bears):
        travel_dt = min(dt, max(0.0, self.life))
        start = self.pos.copy()
        end = start + self.vel * travel_dt
        self.life -= travel_dt
        wall_t, wall = (None, None) if self.owner.name == '모티스' else first_wall_hit(start, end, self.radius, obstacles)
        targets = fighters + bears
        limit=wall_t if wall_t is not None else 1.0
        barrier_t=windmill_contact(self,start,end,fighters)
        barrier=barrier_t is not None and (wall_t is None or barrier_t<wall_t)
        if barrier:limit=barrier_t;wall=None
        hits=projectile_contacts(self,start,end,targets,active_objectives,limit,barrier or wall is not None)
        self.pos=start.lerp(end,limit)
        if self.owner.name == '보':
            if barrier and not hits:add_effect(self.pos,18,(147,246,230),.18,2);return False
            if hits:
                t,_,target=hits[0];self.pos=start.lerp(end,t)
                if getattr(target,'deflect',0)>0:
                    target.charge_super(5);return False
            if hits or self.life<=0 or not ARENA.collidepoint(self.pos) or wall is not None:
                for t in targets:
                    if t.alive and t.team!=self.team and self.pos.distance_squared_to(t.pos)<=(self.explosion_radius+t.radius)**2 and not getattr(t,'deflect',0)>0:
                        if t.hurt(self.damage,self.owner)>0:normal_charge(self.owner,11.825)
                damage_devices_area(self.owner,self.pos,self.explosion_radius,self.damage)
                for o in active_objectives:
                    if objective_area_contains(self.pos,self.explosion_radius,o):projectile_objective_damage(self,o,active_cubes,self.pos)
                add_effect(self.pos,round(self.explosion_radius),(255,195,65),.25,3);return False
        for t,kind,target in hits:
            self.pos=start.lerp(end,t)
            if kind==1:
                projectile_objective_damage(self,target,active_cubes,self.pos)
                if not self.pierce:return False
                continue
            if kind==2:
                target.hurt(self.damage,self.owner);self.hit_targets.add(target)
                if not self.pierce:return False
                continue
            if not target.alive:continue
            if getattr(target, 'deflect', 0) > 0:
                target.charge_super(5)
                return False
            actual = target.hurt(self.damage, self.owner)
            if actual and self.owner.name == '스파크':
                normal_charge(self.owner,20.)
                if isinstance(self,SparkOrb):self.on_actor_hit(target)
            if actual and self.owner.name == '니타':
                normal_charge(self.owner, 20)
                if self.owner.star == 0:
                    for b in bears:
                        if b.alive and b.owner is self.owner:
                            overheal(b, 1094,source=self.owner)
            if actual > 0 and self.owner.name == '셸리':
                ultimate = self.color == YELLOW
                self.owner.charge_super(4.8) if ultimate else normal_charge(self.owner, 10.05)
                if ultimate and hasattr(target, 'knockback_timer'):
                    target.knockback_vector = self.vel.normalize()
                    target.knockback_speed = 420
                    target.knockback_timer = shelly_knockback_duration(self.launch_pos.distance_to(target.pos))
                if ultimate and self.owner.star == 0 and isinstance(target, Fighter):
                    target.slow_timer = max(target.slow_timer, 2)
                    target.slow_factor = 0.45
                if self.focused and isinstance(target, Fighter):
                    target.slow_timer += 0.5
                    target.slow_factor = 0.7
            if actual > 0 and self.owner.name == '모티스' and isinstance(target, Fighter):
                self.owner.charge_super(30.15)
                heal_fighter(self.owner, actual, reason="lifesteal")
            self.hit_targets.add(target)
            if not self.pierce:
                return False
        self.pos=start.lerp(end,limit)
        if barrier:add_effect(self.pos,18,(147,246,230),.18,2);return False
        if not ARENA.collidepoint(self.pos):
            self.leave_fire();return False
        if wall is not None:
            if self.owner.name=='셸리' and self.color==YELLOW:
                self.leave_fire()
                if wall.kind=='wall':
                    obstacles.remove(wall);debris(wall.rect.center);add_effect(self.pos,35,YELLOW)
                else:return False
            else:return False
        if self.life <= 1e-08:
            self.leave_fire()
            return False
        return True
    def _projectile5(self, dt, obstacles, *args):
        steps = max(1, math.ceil(self.speed_value * dt / max(2, self.radius * 0.6))) if self.owner.name=='셸리' and self.color==YELLOW else 1
        sub_dt = dt / steps
        for _ in range(steps):
            if not self._core_update(sub_dt, obstacles, *args):
                return False
        return True
    def draw(self):
        if graphics_level == 0:
            smooth_draw132.circle(screen, self.color, self.pos, max(2, round(self.radius)))
            return
        angle = round(math.degrees(math.atan2(self.vel.y, self.vel.x)) / 22.5) % 16
        img = shot_sprite68(self.owner.name, tuple(self.color), round(self.radius), angle, self.color == YELLOW)
        CombatVisuals.projectile(self)
        screen.blit(img, img.get_rect(center=(round(self.pos.x), round(self.pos.y))))
    def leave_fire(shot):
        if shot.fire_group is not None and (not shot.fire_done):
            shot.fire_done = True
            shot.fire_group.add(shot.pos)
    def update(self, dt, obstacles, *args):
        if self.returning:
            if not self.owner.alive:
                return False
            delta = self.owner.pos - self.pos
            if delta.length_squared() <= (self.speed_value * dt) ** 2:
                return False
            self.vel = delta.normalize() * self.speed_value
            self.life = 2.0
        result = self._projectile5(dt, obstacles, *args)
        if not result:
            if self.fire_group is not None:
                self.leave_fire()
                self.fire_group.pending -= 1
                self.fire_group = None
            if self.return_enabled and (not self.returning) and self.owner.alive:
                self.returning = True
                self.hit_targets.clear()
                self.objective_hits = set()
                self.life = 2.0
                return True
        return result

# ===== src/combat/devices.py =====
class Mine:
    def __init__(self, pos, team, owner):
        self.pos = pygame.Vector2(pos)
        self.team = team
        self.owner = owner
        self.alive = True
        self.radius = 12
        self.explosion_radius = 60
        self.damage = 2880
    def _core_update(self, fighters, bears, dt):
        if not self.alive:
            return False
        targets = fighters + bears
        for target in targets:
            if target.alive and target.team != self.team and (distance(self.pos, target.pos) < 35):
                for enemy in targets:
                    if enemy.alive and enemy.team != self.team and (distance(self.pos, enemy.pos) <= self.explosion_radius):
                        enemy.hurt(self.damage, self.owner)
                add_effect(self.pos, self.explosion_radius, (255, 145, 145), 0.5, 5)
                self.alive = False
                return False
        return True
    def _core_draw(self):
        if not self.alive:
            return
        p = (int(self.pos.x), int(self.pos.y))
        smooth_draw132.circle(screen, (90, 75, 55), p, self.radius)
        smooth_draw132.circle(screen, (255, 185, 55), p, self.radius - 4)
        smooth_draw132.circle(screen, WHITE, p, self.radius, 2)
    def draw(self):
        self._core_draw()
        if self.alive and hasattr(self, 'trigger'):
            interval = 80 if self.trigger < 0.35 else 160
            if pygame.time.get_ticks() // interval % 2 == 0:
                r = int(self.explosion_radius)
                layer = mine_warning_surface(r)
                screen.blit(layer, (int(self.pos.x) - r - 2, int(self.pos.y) - r - 2))
    def update(self, fighters, bears, dt):
        if not self.alive:
            return False
        if getattr(self, 'flight', 0) > 0:
            self.flight = max(0, self.flight - dt)
            self.pos = self.origin.lerp(self.destination, 1 - self.flight / self.flight_total)
            return True
        enemies = [e for e in fighters + bears if e.alive and e.team != self.team]
        if not hasattr(self, 'trigger') and any((distance(e.pos, self.pos) < 35 for e in enemies)):
            self.trigger = 1.15
        if not hasattr(self, 'trigger'):
            return True
        self.trigger -= dt
        if self.trigger > 0:
            return True
        for e in enemies:
            if distance(e.pos, self.pos) <= self.explosion_radius + e.radius:
                if e.hurt(self.damage, self.owner) > 0:
                    self.owner.charge_super(33.475)
                if self.owner.star == 1 and isinstance(e, Fighter):
                    e.stun_timer = max(e.stun_timer, 2)
                else:
                    e.knockback_vector = direction(self.pos, e.pos)
                    e.knockback_timer = 42 / 420
                    e.knockback_speed = 420
        # Bo's super mine explosion also damages the opposing Heist safe.
        for objective in active_objectives:
            if objective_area_contains(self.pos, self.explosion_radius, objective):
                area_objective(self.owner, objective, self.damage)
        damage_devices_area(self.owner, self.pos, self.explosion_radius, self.damage)
        current_obstacles[:] = [o for o in current_obstacles if o.bush or getattr(o, 'kind', 'wall') in ('water', 'steel') or distance(o.rect.center, self.pos) > self.explosion_radius]
        add_effect(self.pos, self.explosion_radius, (255, 145, 145))
        self.alive = False
        return False
class DamageableDevice:
    """Stationary deployable: no ammo, AI, knockback, or objective participation."""
    def hurt(self, damage, attacker=None):
        if not self.alive or (attacker is not None and attacker.team==self.team):return 0.
        actual=min(self.hp,max(0.,damage*attack_scale(attacker)))
        self.hp-=actual
        if actual>0:damage_popup128(self,actual)
        if self.hp<=0:
            self.hp=0.;self.alive=False;add_effect(self.pos,40,(192,145,250),.35,4)
        return actual

def enemy_devices(team):
    return (d for d in current_totems if d.alive and d.team!=team)

def damage_devices_area(owner,pos,radius,damage,obstacles=None,seen=None):
    for d in enemy_devices(owner.team):
        if (seen is not None and d in seen) or not area_contains(pos,radius,d.pos,d.radius):continue
        if obstacles is not None and wall_blocks(pos,d.pos,obstacles):continue
        if seen is not None:seen.add(d)
        d.hurt(damage,owner)

def damage_devices_segment(owner,a,b,radius,damage,seen=None,through_wall=False):
    for d in enemy_devices(owner.team):
        if (seen is not None and d in seen) or segment_dist(d.pos,a,b)>radius+d.radius:continue
        if not through_wall and wall_blocks(a,d.pos,current_obstacles):continue
        if seen is not None:seen.add(d)
        d.hurt(damage,owner)

class Totem(DamageableDevice):
    def __init__(self, pos, team, owner):
        self.pos = pygame.Vector2(pos); self.team = team; self.owner = owner; self.hp = self.max_hp = 1000*summon_scale(owner); self.radius = 12
        self.range = 160; self.alive = True; self.duration = 20.0
    def update(self, fighters, dt):
        if not self.alive:
            return
        self.duration -= dt; self.hp -= self.max_hp/20 * dt
        if self.duration <= 0 or self.hp <= 0:
            self.hp = 0; self.alive = False; add_effect( self.pos, 45, (150, 240, 180), 0.4, 4 )
            return
    def draw(self):
        if not self.alive:
            return
        p = (int(self.pos.x), int(self.pos.y)); smooth_draw132.circle(screen, (115, 220, 160), p, self.range, 1 )
        smooth_draw132.rect(screen, (65, 55, 90), (p[0]-8, p[1]-15, 16, 30), border_radius=4 )
        smooth_draw132.circle(screen, (170, 255, 190), p, 8)
        draw_health_bar( self.pos.x, self.pos.y-25, self.hp, self.max_hp, 34 )
        draw_text( f"{max(0, self.duration):.1f}초", self.pos.x, self.pos.y+25, WHITE, SMALL, True )

# ===== src/graphics/effects.py =====
class Effect:
    def __init__(self, pos, radius, color, life=0.35, width=4):
        self.pos = pygame.Vector2(pos); self.radius = radius; self.color = color; self.life = life; self.max_life = life
        self.width = width
    def update(self, dt):
        self.life -= dt
        return self.life > 0
    def draw(self):
        CombatVisuals.impact(self.pos,self.radius,self.color,self.life/self.max_life,self.width)
class PrimoAttackEffect:
    def __init__(self, pos, direction, length, width, hyper=False, life=.11):
        self.pos = pygame.Vector2(pos)
        self.d = pygame.Vector2(direction)
        if self.d.length_squared() < 1e-8:
            self.d = pygame.Vector2(1, 0)
        else:
            self.d = self.d.normalize()
        self.side = pygame.Vector2(-self.d.y, self.d.x)
        self.length = float(length)
        self.width = float(width)
        self.hyper = hyper
        self.life = life
        self.max_life = life
    update=Effect.update
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1);c=(207,125,255) if self.hyper else (255,129,55)
        d=self.d;side=self.side;p=self.pos+d*(16+(self.length-23)*u)
        for offset in (-.22,.22):
            q=p+side*self.width*offset
            smooth_draw132.line(screen,(255,217,145),q-d*29,q,7)
        smooth_draw132.circle(screen,(94,43,42),p,15)
        smooth_draw132.circle(screen,c,p,12)
        for i in (-1,0,1):
            q=p+d*7+side*i*7;smooth_draw132.circle(screen,(255,222,181),q,5)
        smooth_draw132.circle(screen,(255,247,216),p,18,2)
def add_primo_attack_effect(pos, direction, length, width, hyper=False):
    if len(current_effects) < 160:
        current_effects.append(PrimoAttackEffect(pos, direction, length, width, hyper))

# ===== src/brawlers/nita_bear.py =====
class Bear:
    def _core_hurt(self, damage, attacker=None):
        if not self.alive:
            return 0
        actual_damage = min(self.hp, damage)
        self.hp -= actual_damage
        if actual_damage >= 1:
            damage_popup128(self,actual_damage)
            self.flash_until = pygame.time.get_ticks() + 110
        self.heal_delay = 3.0
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
        return actual_damage
    def _core_update(self, fighters, dt, obstacles):
        if not self.alive:
            return
        if self.burn_timer > 0:
            self.burn_timer = max(0, self.burn_timer - dt)
            self.burn_tick_timer -= dt
            while self.burn_tick_timer <= 0 and self.burn_timer >= 0:
                if not self.alive:
                    break
                self.hurt(450, self.burn_source)
                add_effect(self.pos, 24, (255, 105, 35), 0.3, 3)
                self.burn_tick_timer += 1.0
                if self.burn_timer <= 0:
                    break
        self.attack_cooldown = max(0, self.attack_cooldown - dt)
        self.swipe_timer = max(0, self.swipe_timer - dt)
        self.buff_timer = max(0, self.buff_timer - dt)
        if self.knockback_timer > 0:
            self.pos = move_circle(self.pos, self.knockback_vector * self.knockback_speed * dt, movement_radius(self), obstacles)
            self.knockback_timer = max(0, self.knockback_timer - dt)
            return
        target = min((f for f in (*fighters, *active_bears) if f.alive and f.team != self.team), key=lambda f: self.pos.distance_squared_to(f.pos), default=None)
        objective = None
        if active_mode == '하이스트':
            objective = min((o for o in active_objectives if o.get('hp', 0) > 0 and o.get('team') in (0, 1) and (o['team'] != self.team)), key=lambda o: self.pos.distance_squared_to(o['pos']), default=None)
            if objective is not None and target is not None and (self.pos.distance_squared_to(target.pos) <= self.pos.distance_squared_to(objective['pos'])):
                objective = None
        if target is None and objective is None:
            return
        goal = objective['pos'] if objective is not None else target.pos
        selected = objective if objective is not None else target
        d2 = self.pos.distance_squared_to(goal)
        reach = 60 + (max(0, objective['r'] - 17) if objective is not None else 0)
        speed = fixed_speed(self,self.speed * (1.45 if self.buff_timer > 0 else 1) * syrup_factor(self))
        if getattr(self, '_chase_target71', None) is not selected:
            self._chase_target71 = selected
            self.ai_path.clear()
            self.ai_path_timer = 0.0
        if d2 > reach * reach or wall_blocks(self.pos, goal, obstacles):
            self.ai_path_timer -= dt
            if self.ai_path_timer <= 0:
                _, wall = first_movement_wall_hit(self.pos, goal, movement_radius(self), obstacles, True)
                self.ai_path = [] if wall is None else find_bot_path(self.pos, goal, movement_radius(self), obstacles)
                self.ai_goal = goal.copy()
                self.ai_path_timer = 0.75
            while self.ai_path and self.pos.distance_squared_to(self.ai_path[0]) < 4 ** 2:
                self.ai_path.pop(0)
            waypoint = self.ai_path[0] if self.ai_path else goal
            step = min(speed * dt, self.pos.distance_to(waypoint))
            if step > 0:
                before = self.pos
                self.pos = move_circle(self.pos, direction(self.pos, waypoint) * step, movement_radius(self), obstacles)
                if self.pos.distance_squared_to(before) < (step * 0.15) ** 2:
                    self.ai_path.clear()
                    self.ai_path_timer = min(self.ai_path_timer, 0.15)
        elif self.attack_cooldown <= 1e-09:
            damage = self.damage * (1.5 if self.buff_timer > 0 else 1) * (1.5 if getattr(self, 'paw_boost', False) else 1)
            attack_dir = direction(self.pos, goal)
            self.swipe_direction = round(math.degrees(math.atan2(attack_dir.y, attack_dir.x)) / 45) % 8
            self.swipe_paw *= -1
            self.swipe_duration = 0.19 if self.owner.star == 1 else 0.26
            self.swipe_timer = self.swipe_duration
            if objective is not None:
                if area_objective(self.owner, objective, damage/boss_damage_scale(self.owner)):
                    self.paw_boost = False
            elif target.hurt(damage/boss_damage_scale(self.owner), self.owner) > 0:
                self.owner.charge_super(10)
                self.paw_boost = False
                if self.owner.star == 0 and self.owner.alive:
                    overheal(self.owner, 1092,source=self.owner)
            self.attack_cooldown = 0.24 if self.owner.star == 1 else 0.6
    def _core_draw(self):
        if not self.alive:
            return
        p = (int(self.pos.x), int(self.pos.y))
        smooth_draw132.ellipse(screen, (35, 48, 48), (p[0] - 25, p[1] + 7, 50, 17))
        color = DUO_COLORS[self.team] if active_mode == '듀오 쇼다운' else BLUE if self.team == 0 else RED
        smooth_draw132.ellipse(screen, color, (p[0] - 25, p[1] + 5, 50, 17), 2)
        frame = pygame.time.get_ticks() // 140 % 2 if self.attack_cooldown <= 0 else 0
        flash = getattr(self, 'flash_until', 0) > pygame.time.get_ticks()
        if self.swipe_timer > 0:
            progress = 1 - self.swipe_timer / self.swipe_duration
            phase = 0 if progress < 0.25 else 1 if progress < 0.58 else 2
            d = pygame.Vector2(1, 0).rotate(self.swipe_direction * 45)
            offset = d * (5, 7, 3)[phase]
            sprite = scaled_bear(0, flash, phase + 1, self.swipe_direction, self.swipe_paw, getattr(self, 'hyper_bear', False))
            screen.blit(sprite, (round(p[0] - sprite.get_width() / 2 + offset.x), round(p[1] - 42 * (1.25 if getattr(self, 'hyper_bear', False) else 1) + offset.y)))
            if phase < 2:
                trail = bear_swipe_effect(self.swipe_direction, self.swipe_paw, phase)
                screen.blit(trail, (p[0] - 64, p[1] - 64))
        else:
            sprite = scaled_bear(frame, flash, 0, 0, 1, getattr(self, 'hyper_bear', False))
            screen.blit(sprite, (p[0] - sprite.get_width() // 2, p[1] - int(42 * (1.25 if getattr(self, 'hyper_bear', False) else 1))))
        if self.burn_timer > 0:
            for i in range(3):
                fx = p[0] + random.randint(-15, 15)
                fy = p[1] + random.randint(-15, 15)
                smooth_draw132.circle(screen, (255, 105, 25), (fx, fy), random.randint(3, 6))
        if self.buff_timer > 0:
            smooth_draw132.circle(screen, YELLOW, p, self.radius + 4, 2)
        draw_health_bar(self.pos.x, self.pos.y - 48, self.hp, self.max_hp, 48)
        draw_text('니타의 곰', self.pos.x, self.pos.y + 27, WHITE, SMALL, True)
    def _bear_hurt(self, damage, attacker=None):
        return self._core_hurt(damage * (0.65 if self.fur > 0 else 1), attacker)
    def _bear_update(self, fighters, dt, obstacles):
        self.fur = max(0, self.fur - dt)
        if self.paw_delay > 0:
            self.paw_delay -= dt
            if self.paw_delay <= 0 and self.alive:
                add_effect(self.pos, 100, (190, 130, 255))
                for f in fighters:
                    if f.alive and f.team != self.team and (distance(f.pos, self.pos) <= 99.9 + f.radius):
                        f.stun_timer = max(f.stun_timer, 1)
        return self._core_update(fighters, dt, obstacles)
    def _bear_hurt5(self, damage, attacker=None):
        actual = self._bear_hurt(damage, attacker)
        if attacker is not None:
            credit=attacker.shadow_owner if is_shadow(attacker) else attacker
            credit.stat_damage = getattr(credit, 'stat_damage', 0) + actual
        return actual
    def _bear_hurt53(self, damage, attacker=None):
        return 0 if self.bear_invulnerable > 0 else self._bear_hurt5(damage, attacker)
    def _bear_update53(self, fighters, dt, obstacles):
        self.bear_invulnerable = max(0, self.bear_invulnerable - dt)
        return self._bear_update(fighters, dt, obstacles)
    def _bear_draw53(self):
        self._core_draw()
        if self.alive and self.bear_invulnerable > 0:
            smooth_draw132.circle(screen, WHITE, self.pos, self.radius + 8, 3)
        if self.alive and self.paw_boost:
            smooth_draw132.circle(screen, YELLOW, self.pos, self.radius + 4, 2)
    def _bear_hurt54(self, damage, attacker=None):
        if self.alive and self.bear_invulnerable <= 0:
            damage = absorb_shield(self, damage)
            if damage <= 0:
                return 0
        return self._bear_hurt53(damage, attacker)
    def _bear_update54(self, fighters, dt, obs):
        tick_shield(self, dt)
        return self._bear_update53(fighters, dt, obs)
    def _bear_draw54(self):
        if self.alive and self.hyper_bear:
            smooth_draw132.ellipse(screen, PURPLE, (self.pos.x - 30, self.pos.y + 3, 60, 22), 3)
        self._bear_draw53()
        if self.alive and self.extra_shield > 0:
            smooth_draw132.circle(screen, (130, 220, 255), self.pos, self.radius + 9, 2)
    def _bearupdate63(self, fighters, dt, obs):
        if getattr(self,'spark_stun_left',0)>0 and getattr(self,'knockback_timer',0)<=0:return
        if getattr(self, 'lift_timer', 0) > 0:
            tick_lift(self, dt)
            return
        if getattr(self, 'root_timer', 0) > 0:
            self.root_timer = max(0.0, self.root_timer - dt)
            speed = self.speed
            self.speed = 0.0
            try:
                return self._bear_update54(fighters, dt, obs)
            finally:
                self.speed = speed
        return self._bear_update54(fighters, dt, obs)
    def _bearhurt63(self, damage, attacker=None):
        if getattr(self, 'lift_timer', 0) > 0:
            return 0
        return self._bear_hurt54(damage, attacker)
    def _bearhurt67(self, damage, attacker=None):
        actual = self._bearhurt63(damage, attacker)
        reveal_gear_hit(self, attacker, actual)
        return actual
    def __init__(self, pos, team, owner):
        self.pos = pygame.Vector2(pos)
        self.team = team
        self.owner = owner
        self.hp = 8600
        self.max_hp = 8600
        self.radius = 22
        self.speed = 61
        self.damage = 800
        self.attack_cooldown = 0
        self.swipe_timer = 0.0
        self.swipe_duration = 0.21
        self.swipe_direction = 0
        self.swipe_paw = 1
        self.alive = True
        self.buff_timer = 0
        self.ai_path = []
        self.ai_path_timer = 0
        self.ai_goal = pygame.Vector2(self.pos)
        self.burn_timer = 0
        self.burn_tick_timer = 0
        self.burn_source = None
        self.knockback_vector = pygame.Vector2()
        self.knockback_timer = 0
        self.knockback_speed = 420
        self.paw_delay = 0
        self.fur = 0
        self.bear_invulnerable = 0.0
        self.paw_boost = False
        self.hyper_bear = hyper_on(self.owner)
        self.extra_shield = 0.0
        self.extra_shield_time = 0.0
        self.extra_shield_rate = 0.0
        if self.hyper_bear:
            self.max_hp = int(self.max_hp * 1.2)
            self.hp = self.max_hp
            self.speed *= 1.25
            self.radius = 28
    def draw(self):
        if self.alive and getattr(self,'lift_timer',0)>0:
            ground=self.pos;h=lift_height(self)
            try:
                self.pos=ground-pygame.Vector2(0,h)
                self._bear_draw54()
            finally:self.pos=ground
            draw_lift_ring(ground,h)
            return
        self._bear_draw54()
        if self.alive and getattr(self,'swipe_timer',0)>0 and graphics_level:
            d=pygame.Vector2(1,0).rotate(self.swipe_direction*45);side=pygame.Vector2(-d.y,d.x)
            for i in (-1,0,1):
                q=self.pos+side*i*13;CombatVisuals.arc_lines(q,d,46,30,(255,220,170),3)
        if self.alive and getattr(self, 'lift_timer', 0) > 0:
            smooth_draw132.circle(screen, (220, 250, 255), self.pos, self.radius + 8, 2)
    def hurt(self, damage, attacker=None):
        was = self.alive
        actual = self._bearhurt67(damage*attack_scale(attacker), attacker)
        hit_fx68(self, actual, was)
        return actual
    def update(self, fighters, dt, obs):
        self._bearupdate63(fighters, dt, obs)
        tick_gear_reveal(self, dt)

# ===== src/modes/collectibles.py =====
class Gem:
    def __init__(self, pos):
        self.pos = pygame.Vector2(pos)
        self.alive = True
    def _core_draw(self):
        if self.alive:
            x, y = (int(self.pos.x), int(self.pos.y))
            smooth_draw132.polygon(screen, (190, 80, 255), [(x, y - 11), (x + 9, y - 3), (x + 6, y + 9), (x - 6, y + 9), (x - 9, y - 3)])
            smooth_draw132.polygon(screen, (245, 210, 255), [(x, y - 7), (x + 4, y - 2), (x, y + 5), (x - 4, y - 2)])
    def _gem_draw6(self):
        if not self.alive:
            return
        orig = self.pos.y
        try:
            self.pos.y += math.sin(pygame.time.get_ticks() / 190 + self.pos.x) * 2.5
            self._core_draw()
        finally:
            self.pos.y = orig
    def draw(self):
        return self._gem_draw6()
class PowerCube:
    def __init__(self, pos):
        self.pos = pygame.Vector2(pos); self.alive = True
    def draw(self):
        if not self.alive:
            return
        rect = pygame.Rect( int(self.pos.x - 9), int(self.pos.y - 9), 18, 18 )
        smooth_draw132.rect(screen, (70, 230, 100), rect, border_radius=4 ); smooth_draw132.rect(screen, WHITE, rect, 2, border_radius=4 )
# Shared finite-duration ball physics: both shot types stop at the same time.
# Range is measured from the kicker's center, including the 48px launch offset.

# ===== src/modes/ball.py =====
BALL_NORMAL_RANGE = 7.75 * 30
BALL_SUPER_RANGE = 11.0 * 30
BALL_LAUNCH_OFFSET = 48.0
BALL_ROLL_TIME = 2.6
BALL_DECAY = -60 * math.log(.985)

def ball_curve(remaining):
    return math.expm1(BALL_DECAY * max(0., remaining))

@lru_cache(maxsize=2)
def ball_kick_speed(boosted):
    reach = BALL_SUPER_RANGE if boosted else BALL_NORMAL_RANGE
    c = ball_curve(BALL_ROLL_TIME)
    return (reach - BALL_LAUNCH_OFFSET) * c / (c / BALL_DECAY - BALL_ROLL_TIME)

class Ball:
    def __init__(self):
        self.pos = pygame.Vector2(ARENA.center); self.vel = pygame.Vector2(); self.owner = None; self.radius = 12
        self.last_kicker = None; self.pickup_lock = 0; self.roll_time = 0.
        self._preview_key = None; self._preview = None
    def bounce_obstacle(self, rect):
        closest = pygame.Vector2(clamp(self.pos.x, rect.left, rect.right), clamp(self.pos.y, rect.top, rect.bottom))
        delta = self.pos - closest
        if delta.length_squared() >= self.radius ** 2: return False
        if delta.length_squared() > .001:
            normal = delta.normalize(); depth = self.radius - delta.length()
        else:
            depth, normal = min(((abs(self.pos.x-rect.left),pygame.Vector2(-1,0)),(abs(rect.right-self.pos.x),pygame.Vector2(1,0)),(abs(self.pos.y-rect.top),pygame.Vector2(0,-1)),(abs(rect.bottom-self.pos.y),pygame.Vector2(0,1))),key=lambda item:item[0])
            depth += self.radius
        self.pos += normal * (depth + .01)
        if self.vel.dot(normal) < 0:
            self.vel = self.vel.reflect(normal) * .78
            return True
        return False
    def goal_reached(self):
        return (self.pos.x < ARENA.left-8 or self.pos.x > ARENA.right+8) and 270 < self.pos.y < 450
    def _move_ball(self, seconds, obstacles, trace=None):
        # Recompute the substep from reflected velocity, never the incoming direction.
        steps = max(1, math.ceil(self.vel.length()*seconds / 3.0)); sub = seconds / steps
        for _ in range(steps):
            if trace is not None: px,py=self.pos.x,self.pos.y
            self.pos += self.vel * sub; bounced = False
            if trace is not None: ex,ey=self.pos.x,self.pos.y
            if self.pos.y < ARENA.top+self.radius:
                self.pos.y=ARENA.top+self.radius
                if self.vel.y<0:self.vel.y=-self.vel.y*.8;bounced=True
            elif self.pos.y > ARENA.bottom-self.radius:
                self.pos.y=ARENA.bottom-self.radius
                if self.vel.y>0:self.vel.y=-self.vel.y*.8;bounced=True
            if not 270 < self.pos.y < 450:
                if self.pos.x<ARENA.left+self.radius:
                    self.pos.x=ARENA.left+self.radius
                    if self.vel.x<0:self.vel.x=-self.vel.x*.8;bounced=True
                elif self.pos.x>ARENA.right-self.radius:
                    self.pos.x=ARENA.right-self.radius
                    if self.vel.x>0:self.vel.x=-self.vel.x*.8;bounced=True
            rects=(r for _,r in obstacles.candidates(self.pos,self.radius)) if isinstance(obstacles,ObstacleList) else (o.rect for o in obstacles if not o.bush)
            for r in rects:
                if self.bounce_obstacle(r):bounced=True
            if trace is not None and (bounced or self.pos.x!=ex or self.pos.y!=ey):
                # Retain the point before a collision correction, its endpoint and reflection flag.
                if trace[-1][0].x!=px or trace[-1][0].y!=py:trace.append((pygame.Vector2(px,py),False))
                trace.append((self.pos.copy(),bounced))
            if self.goal_reached():break
    def launch(self, origin, heading, boosted, obstacles, trace=None):
        self.pos=pygame.Vector2(origin); self.vel=heading*ball_kick_speed(boosted); self.roll_time=BALL_ROLL_TIME
        self._move_ball(BALL_LAUNCH_OFFSET/self.vel.length(),obstacles,trace)
    def advance_motion(self, dt, obstacles, trace=None):
        if self.goal_reached():return
        if self.roll_time<=1e-9 or self.vel.length_squared()<=1e-12:
            self.roll_time=0.;self.vel.update(0,0);return
        dt=min(dt,self.roll_time);old=self.roll_time;new=max(0.,old-dt)
        c=ball_curve(old);n=ball_curve(new)
        # Integrate the same decreasing speed curve in both live and preview.
        seconds=max(0.,((c-n)/BALL_DECAY-dt)/c)
        self._move_ball(seconds,obstacles,trace)
        self.vel *= n/c;self.roll_time=new
        if new<=1e-9:self.roll_time=0.;self.vel.update(0,0)
    def update(self, fighters, dt, obstacles):
        if self.owner and (self.owner.knockback_timer>0 or is_floating(self.owner) or getattr(self.owner,"lift_timer",0)>0 or self.owner.jump_timer>0):drop_knocked_ball(self.owner,self)
        if self.owner and self.owner.alive:
            aim=world_mouse(pygame.mouse.get_pos()) if self.owner.human else pygame.Vector2(ARENA.left-40 if self.owner.team==1 else ARENA.right+40,ARENA.centery)
            self.pos=self.owner.pos+direction(self.owner.pos,aim)*27;return
        self.owner=None;self.pickup_lock=max(0,self.pickup_lock-dt)
        self.advance_motion(dt,obstacles)
        if self.goal_reached():return
        for fighter in fighters:
            if fighter.alive and not getattr(fighter,"rebuild_timer",0) and not is_floating(fighter) and fighter.knockback_timer<=0 and fighter.jump_timer<=0 and getattr(fighter,"lift_timer",0)<=0 and not fighter.jump_landing_pending and distance(self.pos,fighter.pos)<self.radius+fighter.radius+12 and (fighter is not self.last_kicker or self.pickup_lock<=0):
                self.owner=fighter;self.last_kicker=None;self.vel.update(0,0);self.roll_time=0.;break
    def kick(self, fighter, target, boosted=False):
        if fear_active(fighter) or not fighter.alive or is_floating(fighter) or fighter.stun_timer>0 or fighter.jump_timer>0 or getattr(fighter,"lift_timer",0)>0 or fighter.knockback_timer>0:return
        if self.owner is not fighter and (self.owner is not None or distance(self.pos,fighter.pos)>=55 or (self.last_kicker is fighter and self.pickup_lock>0)):return
        self.owner=None;self.last_kicker=fighter;self.pickup_lock=.3
        self.launch(fighter.pos,direction(fighter.pos,target),boosted,current_obstacles)
    def predict(self, origin, heading, boosted, obstacles):
        if isinstance(obstacles,ObstacleList):
            terrain=obstacles._index.get('ball_geometry')
            if terrain is None:
                terrain=tuple((o.rect.x,o.rect.y,o.rect.w,o.rect.h,o.bush) for o in obstacles);obstacles._index['ball_geometry']=terrain
        else:terrain=tuple((o.rect.x,o.rect.y,o.rect.w,o.rect.h,o.bush) for o in obstacles)
        key=(origin.x,origin.y,heading.x,heading.y,boosted,terrain)
        if key==self._preview_key:return self._preview
        simulation=Ball();trace=[(pygame.Vector2(origin),False)]
        simulation.launch(origin,heading,boosted,obstacles,trace)
        for _ in range(math.ceil(BALL_ROLL_TIME/SIM_DT68)+1):
            if simulation.roll_time<=0 or simulation.goal_reached():break
            simulation.advance_motion(SIM_DT68,obstacles,trace)
        if trace[-1][0]!=simulation.pos:trace.append((simulation.pos.copy(),False))
        self._preview_key=key;self._preview=(trace,simulation.goal_reached());return self._preview
    def draw(self):
        p = (int(self.pos.x), int(self.pos.y)); smooth_draw132.circle(screen, YELLOW, p, self.radius)
        smooth_draw132.circle(screen, (100, 75, 20), p, self.radius, 2 )
def spawn_ball(obstacles):
    ball=Ball()
    if map_choice=='사용자 맵' and custom_map_saved:
        pos=find_free_position(ball.pos,ball.radius,obstacles)
        if pos is not None:ball.pos=pos
    return ball

# ===== src/core/team_creation.py =====
def create_game(mode, brawler, gadget_choice=0):
    global current_obstacles, current_mines
    global current_effects, current_totems, current_popups, current_new_shots, active_bears
    fighters = []; projectiles = []; current_new_shots=projectiles; bears = []; active_bears=bears; cubes = []; current_mines = []; current_effects = []; current_totems = []; fire_zones.clear();ghosts.clear();ghost_visuals.clear()
    current_popups = []; obstacles = create_map(mode)
    if mode in ("젬 그랩", "핫존", "브롤 볼"):
        obstacles = [ o for o in obstacles if o.rect != pygame.Rect(470, 285, 70, 70) ]
    if mode in ("쇼다운", "듀오 쇼다운", "연습장") and not (map_choice=="사용자 맵" and custom_map_saved):
        spawn = pygame.Vector2(500, 350)
        obstacles = [ o for o in obstacles if o.bush or not o.rect.inflate(100, 100).collidepoint(spawn) ]
    obstacles = ObstacleList(obstacles); current_obstacles = obstacles
    if mode in NEW_MODES or mode=="하이스트":
        fighters,player=create_special_teams(mode,brawler,gadget_choice,obstacles)
    elif mode in SHOWDOWN_MODES:
        fighters, player = create_showdown_fighters(mode,brawler,gadget_choice,obstacles)
    elif mode == "1대1":
        start=duel_spawn(0,17,obstacles,[])
        player=create_fighter(start.x,start.y,0,brawler,True);player.gadget_choice=gadget_choice
        fighters=[player];name=team_bot_name('enemy',0,set(),1)
        if name is not None:
            start=duel_spawn(1,17,obstacles,fighters)
            bot=create_fighter(start.x,start.y,1,name);bot.gadget_choice=random.randrange(2);fighters.append(bot)
    elif mode == "연습장":
        spawn=find_free_position((500,350),ACTOR_MOVE_RADIUS,obstacles) or pygame.Vector2(500,350)
        player = create_fighter(spawn.x, spawn.y, 0, brawler, True); player.gadget_choice = gadget_choice; fighters.append(player)
        for x,y in ((710,350),(500,150),(500,550)):
            pos=find_free_position((x,y),ACTOR_MOVE_RADIUS,obstacles,fighters)
            if pos is not None:fighters.append(TrainingRobot(pos.x,pos.y))
    else:
        spawn=find_free_position((220,350),ACTOR_MOVE_RADIUS,obstacles) or pygame.Vector2(220,350)
        player = create_fighter(spawn.x, spawn.y, 0, brawler, True); player.gadget_choice = gadget_choice; fighters.append(player)
        # 블루 팀은 플레이어의 브롤러도 중복 선택에서 제외
        blue_used = {brawler}; red_used = set()
        for i in range(2):
            if team_slots70("ally")[i]=="없음":continue
            pos = find_free_position( (160, 230 + i * 220),ACTOR_MOVE_RADIUS,obstacles, fighters )
            if pos is not None:
                bot_name = team_bot_name("ally",i,blue_used,2); bot = create_fighter(pos.x, pos.y, 0, bot_name)
                bot.gadget_choice = random.randrange(2); fighters.append(bot)
        for i in range(3):
            if team_slots70("enemy")[i]=="없음":continue
            pos = find_free_position( (780, 220 + i * 110),ACTOR_MOVE_RADIUS,obstacles, fighters )
            if pos is not None:
                bot_name = team_bot_name("enemy",i,red_used,3); bot = create_fighter(pos.x, pos.y, 1, bot_name)
                bot.gadget_choice = random.randrange(2); fighters.append(bot)
    if mode=="연습장":add_support_training_pair(fighters,obstacles)
    ball = BasketBall() if mode=="바스켓 브롤" else spawn_ball(obstacles) if mode == "브롤 볼" else None
    for f in fighters:
        if not f.human and f.name in NAMES:
            f.ai_loadout=(f.gadget_choice,f.star);set_gears(f,random.sample(GEAR_NAMES,2))
        elif f.name not in NAMES:set_gears(f,())
    for f in fighters:
        if not valid_position(f.pos,movement_radius(f),obstacles,fighters,f):
            free=find_free_position(f.pos,movement_radius(f),obstacles,fighters,f,180)
            if free is not None:f.pos=free
        f.invulnerable_timer=0.0
    if mode=="연습장":
        player.hyper_charge=100.;player.super_charge=100.
        for f in fighters[1:]: f.anchor=f.pos.copy(); f.reset_target()
    return ( fighters, player, obstacles, projectiles, bears, cubes, ball )

# ===== src/ai/pathfinding.py =====
@lru_cache(maxsize=32)
def navigation_grid(radius, geometry):
    step = TILE; offset=max(radius,TILE/2); cols = int((ARENA.width - offset - radius) // step) + 1; rows = int((ARENA.height - offset - radius) // step) + 1
    left, top = ARENA.left + offset, ARENA.top + offset; rects = [pygame.Rect(r) for r in geometry]; blocked = set()
    for r in rects:
        x0=max(0,math.floor((r.left-radius-left)/step));x1=min(cols-1,math.ceil((r.right+radius-left)/step))
        y0=max(0,math.floor((r.top-radius-top)/step));y1=min(rows-1,math.ceil((r.bottom+radius-top)/step))
        for x in range(x0,x1+1):
            px=left+x*step
            for y in range(y0,y1+1):
                py=top+y*step
                if (px-clamp(px,r.left,r.right))**2+(py-clamp(py,r.top,r.bottom))**2<radius**2:blocked.add((x,y))
    return frozenset(blocked)
@lru_cache(maxsize=32)
def nav_geometry_index(radius,geometry):
    grid={}
    for coords in geometry:
        r=pygame.Rect(coords);pad=math.ceil(radius)+1
        for x in range((r.left-pad)//60,(r.right+pad)//60+1):
            for y in range((r.top-pad)//60,(r.bottom+pad)//60+1):
                grid.setdefault((x,y),[]).append(r)
    return grid
@lru_cache(maxsize=16384)
def nav_edge_clear72(radius,geometry,a,b):
    a,b=pygame.Vector2(a),pygame.Vector2(b);grid=nav_geometry_index(radius,geometry)
    for x in range(math.floor(min(a.x,b.x)/60),math.floor(max(a.x,b.x)/60)+1):
        for y in range(math.floor(min(a.y,b.y)/60),math.floor(max(a.y,b.y)/60)+1):
            for rect in grid.get((x,y),()):
                if swept_circle_rect(a,b,max(0,radius-.001),rect) is not None:return False
    return True
def compute_bot_path(start, goal, radius, obstacles):
    step = TILE; offset=max(radius,TILE/2); cols = int((ARENA.width - offset - radius) // step) + 1; rows = int((ARENA.height - offset - radius) // step) + 1
    left, top = ARENA.left + offset, ARENA.top + offset
    def cell(pos):
        x, y = pos
        return ( int(round((x - left) / step)), int(round((y - top) / step)) )
    def coords(node):
        return (left + node[0] * step, top + node[1] * step)
    def point(node):
        return pygame.Vector2(coords(node))
    if isinstance(obstacles,ObstacleList):
        geometry=obstacles._index.get('navigation_geometry')
        if geometry is None:
            geometry=tuple(tuple(o.rect) for o in obstacles if not o.bush);obstacles._index['navigation_geometry']=geometry
    else:geometry=tuple(tuple(o.rect) for o in obstacles if not o.bush)
    geometry += tuple(tuple(r) for r in solid_safe_rects(obstacles))
    blocked = navigation_grid(radius, geometry); begin, finish = cell(start), cell(goal)
    begin = ( clamp(begin[0], 0, cols - 1), clamp(begin[1], 0, rows - 1) )
    finish = ( clamp(finish[0], 0, cols - 1), clamp(finish[1], 0, rows - 1) )
    # Rounding to the nearest cell may put the start inside a wall, or on its far side.
    def reachable_start(node):
        return node not in blocked and first_movement_wall_hit(start,point(node),radius,obstacles,True)[1] is None
    if not reachable_start(begin):
        nearby=sorted(((x,y) for x in range(max(0,begin[0]-2),min(cols,begin[0]+3)) for y in range(max(0,begin[1]-2),min(rows,begin[1]+3))),key=lambda n:point(n).distance_squared_to(start))
        begin=next((n for n in nearby if reachable_start(n)),None)
        if begin is None:return []
    if finish in blocked:
        finish=min(((x,y) for x in range(cols) for y in range(rows) if (x,y) not in blocked),
                   key=lambda n:(left+n[0]*step-goal.x)**2+(top+n[1]*step-goal.y)**2,default=None)
        if finish is None:return []
    queue = [(0, begin, 0)]; came, cost = {}, {begin: 0}
    while queue:
        _, current, queued_cost = heapq.heappop(queue)
        if queued_cost != cost[current]:continue
        if current == finish:
            break
        for dx, dy in (
            (1, 0), (-1, 0), (0, 1), (0, -1),
            (1, 1), (1, -1), (-1, 1), (-1, -1)
        ):
            nxt = current[0] + dx, current[1] + dy
            if not (
                0 <= nxt[0] < cols
                and 0 <= nxt[1] < rows
            ):
                continue
            if nxt in blocked:
                continue
            if dx and dy:
                if (
                    (current[0] + dx, current[1]) in blocked
                    or (current[0], current[1] + dy) in blocked
                ):
                    continue
            if not nav_edge_clear72(radius,geometry,coords(current),coords(nxt)):continue
            new_cost = cost[current] + ( 1.414 if dx and dy else 1 )
            if new_cost < cost.get(nxt, float("inf")):
                cost[nxt] = new_cost; came[nxt] = current; heuristic = math.hypot( finish[0] - nxt[0], finish[1] - nxt[1] )
                heapq.heappush( queue, (new_cost + heuristic, nxt, new_cost) )
    if finish not in came and finish != begin:
        return []
    route, node = [], finish
    while node != begin:
        route.append(point(node)); node = came[node]
    route.reverse()
    if point(begin).distance_squared_to(start)>4**2:route.insert(0,point(begin))
    return route
def follow_bot_path(bot, target, dt, obstacles):
    bot.ai_path_timer -= dt
    if (
        bot.ai_path_timer <= 0
        or (
            bot.ai_path
            and bot.ai_path_timer < .45 and bot.ai_goal.distance_to(target) > 110
        )
    ) and (not _ai_running68 or _path_budget68>0):
        bot.ai_path = find_bot_path( bot.pos, target, movement_radius(bot), obstacles ); bot.ai_goal = pygame.Vector2(target)
        bot.ai_path_timer = random.uniform(.85,1.15)
    while bot.ai_path and distance(bot.pos, bot.ai_path[0]) < 4:
        bot.ai_path.pop(0)
    if not bot.ai_path:
        if distance(bot.pos,target)>2:
            move=direction(bot.pos,target); bot.move(move.x,move.y,dt,obstacles)
        return
    move = direction(bot.pos, bot.ai_path[0]); before = pygame.Vector2(bot.pos); bot.move(move.x, move.y, dt, obstacles)
    if bot.pos.distance_to(before) < min(.5,dt*15) and move.length_squared():
        bot.ai_path = []; bot.ai_path_timer = 0.15

# ===== src/combat/attack_input.py =====
def normal_attack_ready(f):
    return (f.alive and not fear_active(f) and not getattr(f,"rebuild_timer",0) and not is_floating(f) and (f.ammo>0 or (f.name=='스타 노바' and f.nova_form_timer>0 and hyper_on(f))) and f.attack_cooldown<=1e-9
            and f.stun_timer<=0 and f.jump_timer<=0 and getattr(f,"silence_timer",0)<=0
            and not getattr(f,'mortis_left',0) and not getattr(f,'lift_timer',0) and not getattr(f,'mina_pending',None) and not getattr(f,'meg_pending',None) and not getattr(f,'meg_burst',None)
            and not (f.name=='엘 프리모' and f.el_combo_hits>0)
            and not (f.name=='보' and f.bo_shots))
def request_normal_attack(f, target, projectiles, fighters, bears):
    # No input buffering: reject an unavailable attack, never replay a click.
    if f.name=='스파크' and spark_live_orb(f,projectiles) is not None:return
    if normal_attack_ready(f):
        f.attack(target,projectiles,fighters,bears)

# ===== src/core/match_input.py =====
class MatchInput:
    """MatchContext behavior component; shared engine state is resolved at build time."""
    def handle_input(self):
        global battle_hud_hidden
        self.mouse = world_mouse(pygame.mouse.get_pos())
        if self.player.name=='시리우스':self.player.sirius_follow=self.auto_aim
        self.auto_target=None
        if self.auto_aim and self.player.alive:
            target = get_target(self.player, self.fighters, self.bears)
            self.auto_target=target
            if target is not None and not (self.player.name=='스파크' and 1 in self.aim_buttons and (getattr(self,'spark_aim_orb',None) is not None or spark_held(self.player,self.projectiles) is not None)) and not (self.player.name=='더그' and 3 in self.aim_buttons): self.mouse = auto_aim_point120(self.player,target,3 in self.aim_buttons)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()
            if self.game_over and (not self.result_ready125() or not self.rewarded):
                if event.type==pygame.KEYDOWN and event.key==pygame.K_F11:toggle_fullscreen()
                continue
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_c):
                    if self.aim_buttons:
                        self.aim_buttons.clear()
                        continue
                    if event.key == pygame.K_ESCAPE:
                        return True, None
                    continue
                if self.game_over and event.key==pygame.K_RETURN:
                    if not self.rewarded:reward5(self.player,self.result);save_profile()
                    return True, 'retry'
                if event.key == pygame.K_p:
                    self.paused = not self.paused; self.aim_buttons.clear()
                if event.key == pygame.K_F11:
                    toggle_fullscreen(); self.aim_buttons.clear(); continue
                if event.key==pygame.K_F2:
                    battle_hud_hidden=not battle_hud_hidden;self.aim_buttons.clear()
                    if not self.auto_aim or (isinstance(self.ball,BasketBall) and self.ball.owner is self.player):self.mouse=world_mouse(pygame.mouse.get_pos())
                    continue
                if event.key==pygame.K_F3:toggle_diagnostics();continue
                if event.key==pygame.K_F4:toggle_replay68();self.replay_frames.clear();self.replay_until=0.;continue
                if event.key==pygame.K_F7 and not self.player.alive and not self.game_over:
                    self.spectator_auto=not self.spectator_auto;self.spectator_clock=0.;continue
                if self.game_over and event.key in (pygame.K_PAGEUP,pygame.K_PAGEDOWN):
                    self.result_page=max(0,min((len(self.fighters)-1)//10,self.result_page+(1 if event.key==pygame.K_PAGEDOWN else -1)));continue
                if self.paused or self.countdown > 0 or self.replay_until>0 or self.round_pause>0: continue
                if not self.player.alive and not self.game_over and event.key in (pygame.K_LEFT,pygame.K_RIGHT):
                    self.spectator=select_spectator(self.player,self.fighters,self.spectator,-1 if event.key==pygame.K_LEFT else 1);self.spectator_clock=0.
                    continue
                if event.key == pygame.K_q:
                    self.auto_aim = not self.auto_aim
                    if self.player.name=='시리우스':self.player.sirius_follow=self.auto_aim
                if event.key == pygame.K_v: self.player.pin_until=pygame.time.get_ticks()+1800
                if event.key == pygame.K_TAB: self.player.show_stats=not getattr(self.player,"show_stats",False)
                if event.key==pygame.K_h:
                    if not self.game_over and refill_player(self.player):
                        add_popup(self.player.pos,'CHEAT ACTIVE!',(255,226,92))
                    continue
                if fear_active(self.player) or not self.player.alive or self.player.rebuild_timer>0 or is_floating(self.player) or getattr(self.player,"lift_timer",0)>0:continue
                if not self.game_over and event.key==pygame.K_r:activate_hyper(self.player)
                if not self.game_over and event.key == pygame.K_f and self.ball and self.ball.owner is self.player:
                    pass_ball(self.ball, self.player, self.fighters)
                if not self.game_over and event.key == pygame.K_SPACE and self.player.name=='스파크':
                    if not getattr(event,'repeat',False) and spark_stop_enabled('space'):spark_stop(self.player,self.projectiles)
                if not self.game_over and event.key == pygame.K_e:
                    self.player.use_gadget( self.mouse, self.bears, self.fighters )
            if event.type==pygame.MOUSEBUTTONDOWN and event.button==1:
                click=logical_mouse(event.pos)
                if self.game_over:
                    if pygame.Rect(330,603,340,45).collidepoint(click):
                        if not self.rewarded:reward5(self.player,self.result);save_profile()
                        return True, 'retry'
                    if pygame.Rect(710,603,264,45).collidepoint(click):
                        if not self.rewarded:reward5(self.player,self.result);save_profile()
                        return True, None
                elif self.paused:
                    if pygame.Rect(340,296,320,64).collidepoint(click):self.paused=False;self.aim_buttons.clear();continue
                    if pygame.Rect(340,385,320,64).collidepoint(click):return True, None
            if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3) and not self.game_over and not self.paused and self.countdown <= 0 and self.replay_until<=0 and self.round_pause<=0 and self.player.alive:
                if not self.player.rebuild_timer and not fear_active(self.player):
                    self.aim_buttons.add(event.button)
                    if event.button==3:self.right_press_at=pygame.time.get_ticks()
                    if event.button==1:
                        self.spark_aim_orb=None
                        if self.player.name=='스파크' and not (self.ball and self.ball.owner is self.player):
                            self.spark_aim_orb=spark_held(self.player,self.projectiles)
                            # A press controlling a moving orb is consumed. Its release
                            # must never redirect it or accidentally launch a new shot.
                            if self.spark_aim_orb is None and spark_live_orb(self.player,self.projectiles) is not None:
                                if spark_stop_enabled('click'):spark_stop(self.player,self.projectiles)
                                self.aim_buttons.discard(1)
            if event.type == pygame.WINDOWFOCUSLOST:
                self.aim_buttons.clear()
            if event.type == pygame.MOUSEBUTTONUP:
                if event.button not in self.aim_buttons: continue
                self.aim_buttons.discard(event.button)
                spark_aim=getattr(self,'spark_aim_orb',None) if event.button==1 else None
                if event.button==1:self.spark_aim_orb=None
                if self.game_over or self.paused or self.countdown>0 or self.replay_until>0 or self.round_pause>0: continue
                self.mouse=world_mouse(event.pos)
                if self.auto_aim and spark_aim is None and not (event.button==1 and self.player.name=='스파크' and spark_held(self.player,self.projectiles) is not None) and not (event.button==3 and self.player.name=='더그') and not (isinstance(self.ball,BasketBall) and self.ball.owner is self.player):
                    target=get_target(self.player,self.fighters,self.bears)
                    if target is not None:self.mouse=auto_aim_point120(self.player,target,event.button==3)
                if fear_active(self.player) or not self.player.alive or self.player.rebuild_timer>0 or is_floating(self.player) or getattr(self.player,"lift_timer",0)>0: continue
                if event.button == 3:
                    if self.player.name=='시리우스':self.player.sirius_follow=self.auto_aim
                    target=self.mouse
                    if self.player.name=='서지' and self.auto_aim and not (self.ball and self.ball.owner is self.player) and pygame.time.get_ticks()-getattr(self,'right_press_at',0)<220:target=self.player.pos
                    if self.player.name=='더그' and not (self.ball and self.ball.owner is self.player):
                        if pygame.time.get_ticks()-getattr(self,'right_press_at',0)<DOUG_TAP_MS:target=self.player.pos
                    super_action(self.player,target,self.projectiles,self.fighters,self.bears,self.ball)
                elif event.button == 1:
                    if spark_aim is not None:
                        if spark_aim in self.projectiles and not blocked63(self.player):spark_aim.redirect(self.mouse,self.fighters,self.bears)
                        continue
                    if self.player.name=='스파크' and not (self.ball and self.ball.owner is self.player) and spark_held(self.player,self.projectiles) is not None:
                        spark_redirect(self.player,self.projectiles,self.mouse);continue
                    if self.player.jump_timer>0:continue
                    if self.mode in ("브롤 볼","바스켓 브롤"):
                        if self.ball.owner == self.player:
                            self.ball.kick(self.player, self.mouse)
                        elif (
                            self.ball.owner is None and self.mode=="브롤 볼"
                            and distance(self.ball.pos, self.player.pos) < 55
                        ):
                            self.ball.kick(self.player, self.mouse)
                        else:
                            request_normal_attack(self.player,self.mouse,self.projectiles,self.fighters,self.bears)
                    else:
                        request_normal_attack(self.player,self.mouse,self.projectiles,self.fighters,self.bears)
        if self.paused or self.game_over or self.countdown > 0 or not self.player.alive or self.round_pause>0 or self.replay_until>0:
            self.aim_buttons.clear()
        return False, None

# ===== src/core/match_simulation.py =====
class MatchSimulation:
    """MatchContext behavior component; shared engine state is resolved at build time."""
    def simulate_frame(self, combat_dt):
        sim_start=perf_counter()
        if self.paused or self.game_over or self.countdown>0 or self.replay_until>0:
            self.accumulator=0.;self.steps=0
        else:
            self.accumulator,self.steps=fixed_steps68(self.accumulator,combat_dt)
        frame_keys=pygame.key.get_pressed() if self.steps else None
        for _ in range(self.steps):
            if self.simulate_tick(frame_keys):
                break
        perf68['sim'] = perf_counter() - sim_start
    def simulate_tick(self, frame_keys):
        dt=SIM_DT68
        begin_tick68(self.fighters,self.bears,self.projectiles)
        self.elapsed+=dt
        refresh_syrup_cache(self.projectiles)
        for f in self.fighters:clear_poco_status(f)
        if not self.game_over and not self.paused and self.countdown <= 0 and self.replay_until<=0 and not (
            self.mode in ROUND_MODES and self.round_pause > 0
        ):
            self.update_combat(dt, frame_keys)
            self.update_mode_rules(dt)
        if self.mode in ROUND_MODES and self.round_pause > 0 and not self.game_over and not self.paused:
            self.round_pause -= dt
            if self.round_pause <= 0:
                current_mines.clear();fire_zones.clear();ghosts.clear();ghost_visuals.clear(); current_effects.clear(); current_totems.clear(); current_popups.clear(); self.projectiles.clear();clear_damian_walls127(self.obstacles)
                self.aim_buttons.clear(); self.bears.clear()
                if self.mode=="1대1":
                    # Ignore old round positions when allocating both new spawns.
                    for f in self.fighters:f.alive=False
                for i, f in enumerate(self.fighters):
                    x = (220 if f.team == 0 else 780) if self.mode=="1대1" else (190 if f.team == 0 else 810); y = 365 if self.mode=="1대1" else 220 + (i % 3) * 130
                    spawn = duel_spawn(f.team,movement_radius(f),self.obstacles,self.fighters,f) if self.mode=="1대1" else find_free_position((x,y),movement_radius(f),self.obstacles,self.fighters,f,180)
                    f.pos = ( spawn if spawn is not None else pygame.Vector2(x, y) ); f.hp = f.max_hp; f.alive = True; f.ammo = ammo_capacity(f)
                    f.reload_timer = 0; f.attack_cooldown = 0; f.gadgets = 2; f.dash_timer = 0; f.shield_timer = 0
                    clear_round_protection(f); f.stun_timer = 0; f.gems = 0; f.bo_shots.clear(); f.el_combo_hits = 0
                    f.el_combo_timer = 0; f.jump_timer = 0; f.jump_height = 0; f.jump_landing_pending = False; f.burn_timer = 0
                    f.knockback_timer = 0
                self.result = ""
        if self.mode == "브롤 볼" and self.elapsed >= 180 and self.score[0] == self.score[1] and not self.overtime and not self.game_over:
            self.overtime = True
            for o in self.obstacles[:]:
                if not o.bush and not isinstance(o,DamianWall): debris(o.rect.center)
            self.obstacles[:]=[o for o in self.obstacles if o.kind in ("steel","water") or isinstance(o,DamianWall)]
        if self.elapsed >= (150 if self.mode=="바스켓 브롤" else 240 if self.overtime else 180) and self.mode not in ("쇼다운", "듀오 쇼다운", "녹아웃", "1대1", "연습장","빅 게임",*PVE_MODES) and not self.game_over and not (self.mode == "젬 그랩" and self.gem_winner is not None):
            self.game_over = True; final_score=self.score[:]
            if self.mode=="하이스트":final_score=[self.objectives[0]['hp'],self.objectives[1]['hp']]
            if self.mode=="젬 그랩":final_score=[sum(f.gems for f in self.fighters if f.team==t) for t in (0,1)]
            if self.mode=="바운티" and final_score[0]==final_score[1] and blue_star_team is not None:final_score[blue_star_team]+=.1
            self.result = "시간 종료: 무승부" if final_score[0] == final_score[1] else ("블루 승리!" if final_score[0] > final_score[1] else "레드 승리!")
        end_tick68(self.fighters,self.bears)
        if self.game_over or (self.mode=='브롤 볼' and tuple(self.score)!=self.last_score):
            self.accumulator=0.;return True
        return False
    def update_combat(self, dt, frame_keys):
        global blue_star_team, blue_star_holder
        keys = frame_keys
        for f in self.fighters:
            f.revive_status.tick(f,dt,self.obstacles)
            if f.alive or revive_pending(f):self.respawn_timers.pop(f,None)
        if self.mode in RESPAWN_MODES or self.mode=="연습장":
            for f in self.fighters:
                if self.mode=="연습장" and f is not self.player:continue
                if getattr(f,"pve_robot",False) or getattr(f,"big_brawler",False):continue
                if not f.alive and not revive_pending(f) and f not in self.respawn_timers:
                    self.respawn_timers[f] = PVE_RESPAWN if self.mode in PVE_MODES else TEAM_RESPAWN
                    if self.mode == "젬 그랩" and f.gems:
                        for _ in range(f.gems):
                            a = random.random() * math.tau; r = random.randint(8, 28)
                            pos = find_free_position(f.pos + pygame.Vector2(math.cos(a), math.sin(a)) * r, 11, self.obstacles)
                            if pos is not None:
                                self.gems.append(Gem(pos))
                        f.gems = 0
                    if self.ball is not None and self.ball.owner is f:
                        self.ball.owner = None; self.ball.pos = pygame.Vector2(f.pos); self.ball.vel = pygame.Vector2()
            for f in list(self.respawn_timers):
                self.respawn_timers[f] -= dt
                if self.respawn_timers[f] <= 0:
                    spawn=respawn_point(self,f)
                    rebuild_actor(f,spawn)
                    del self.respawn_timers[f]
        if self.mode == "듀오 쇼다운":
            update_duo_respawns(self.fighters,self.respawn_timers,dt,self.obstacles)
        combat_actors=self.fighters+[s for s in self.bears if is_shadow(s)]
        tick_float_statuses(combat_actors,dt,self.obstacles)
        tick_poco_fields(combat_actors,dt)
        for f in combat_actors:clear_poco_status(f)
        tick_fire_zones(self.fighters,self.bears,dt)
        tick_safe_burns(self.objectives,dt)
        tick_ghosts(self.fighters,self.bears,dt)
        tick_candy_status(self.fighters,self.bears,self.projectiles,dt)
        tick_spark_status(self.fighters,self.bears,self.projectiles,dt)
        self.player.update(dt, self.projectiles)
        player_feared=fear_step(self.player,dt,self.obstacles)
        if not self.player.rebuild_timer and not player_feared:self.player.process_combo(dt, self.fighters, self.bears)
        if self.player.alive and not self.player.rebuild_timer and not player_feared:
            dx = ( int(keys[pygame.K_d]) - int(keys[pygame.K_a]) ); dy = ( int(keys[pygame.K_s]) - int(keys[pygame.K_w]) )
            self.player.move(dx, dy, dt, self.obstacles)
        ai_start=perf_counter() if diagnostics else 0.
        for bot in self.fighters:
            if bot is self.player or not bot.alive:
                continue
            if getattr(bot,"pve_robot",False):
                if fear_active(bot):bot.tick_target(dt);fear_step(bot,dt,self.obstacles)
                else:tick_robot_with_budget(bot,self,dt)
                continue
            if bot.rebuild_timer>0:
                bot.update(dt,self.projectiles);continue
            if self.mode=="연습장":
                bot.tick_target(dt);fear_step(bot,dt,self.obstacles);continue
            bot._brain131=True
            bot.gadget_choice,bot.star=bot.ai_loadout
            bot.update(dt, self.projectiles)
            if fear_step(bot,dt,self.obstacles):continue
            if bot.hyper_charge>=100 and should_hyper120(bot,self.fighters,self.bears):activate_hyper(bot)
            if not bot.alive or bot.lift_timer > 0: continue
            if bot.knockback_timer > 0:
                apply_knockback(bot,dt,self.obstacles)
                continue
            bot.process_combo(dt, self.fighters, self.bears)
            if bot_emergency68(bot,self.fighters,self.bears,dt,self.obstacles,self.projectiles):continue
            if bot.name=='메그' and not bot.meg_mech and bot.super_charge>=100 and not meg_cc(bot):bot.use_super(bot.pos,self.projectiles,self.fighters,self.bears)
            if self.mode=="바스켓 브롤":
                basket_ai(self,bot,dt)
            elif self.mode == "브롤 볼" and self.ball is not None:
                if bot.jump_timer > 0:
                    continue
                if self.ball.owner == bot:
                    goal_x = ( ARENA.left - 80 if bot.team == 1 else ARENA.right + 80 )
                    goal = pygame.Vector2( ARENA.right - 30 if bot.team == 0 else ARENA.left + 30, ARENA.centery )
                    bot_move_toward( bot, goal, dt, self.obstacles )
                    if distance(bot.pos, goal) < 230 and random.random() < frame_chance((.018,.07,.23)[difficulty], dt) and (difficulty!=2 or not wall_blocks(bot.pos,pygame.Vector2(goal_x,ARENA.centery),self.obstacles)):
                        super_action(bot, (goal_x, ARENA.centery), self.projectiles, self.fighters, self.bears, self.ball) if bot.super_charge >= 100 else self.ball.kick(bot, (goal_x, ARENA.centery))
                    elif bot.hp < bot.max_hp * .5 and random.random() < frame_chance((.008,.035,.12)[difficulty], dt):
                        pass_ball(self.ball, bot, self.fighters)
                elif self.ball.owner is None:
                    if resource_claim120(bot,self.ball.pos,self.fighters):
                        bot_move_toward(bot,self.ball.pos,dt,self.obstacles)
                        if self.ball.pos.distance_squared_to(bot.pos)>45**2:opportunistic_attack(bot,self.fighters,self.bears,self.obstacles,self.projectiles,get_target(bot,self.fighters,self.bears))
                    else:update_ai(bot,self.fighters,self.bears,dt,self.obstacles,self.projectiles)
                else:
                    update_ai( bot, self.fighters, self.bears, dt, self.obstacles, self.projectiles )
            else:
                if self.mode == "하이스트":
                    obj=self.objectives[1-bot.team]
                    enemy=get_target(bot,self.fighters,self.bears)
                    if enemy is not None and bot.pos.distance_squared_to(enemy.pos)<=(bot.attack_range+45)**2:
                        update_ai(bot,self.fighters,self.bears,dt,self.obstacles,self.projectiles)
                    elif obj['hp']>0:
                        if bot.pos.distance_squared_to(obj['pos'])<(bot.attack_range+obj['r'])**2 and normal_attack_ready(bot) and not wall_blocks(bot.pos,obj['pos'],self.obstacles):
                            bot.attack(obj['pos'],self.projectiles,self.fighters,self.bears)
                        else:bot_move_toward(bot,obj['pos'],dt,self.obstacles)
                elif self.mode == "젬 그랩" and self.gems:
                    target_gem = min( self.gems, key=lambda g: distance(bot.pos, g.pos) )
                    if distance(bot.pos, target_gem.pos) < 250 and resource_claim120(bot,target_gem.pos,self.fighters):
                        bot_move_toward(bot,target_gem.pos,dt,self.obstacles)
                        opportunistic_attack(bot,self.fighters,self.bears,self.obstacles,self.projectiles,get_target(bot,self.fighters,self.bears))
                    else:
                        update_ai( bot, self.fighters, self.bears, dt, self.obstacles, self.projectiles )
                else:
                    update_ai( bot, self.fighters, self.bears, dt, self.obstacles, self.projectiles )
        if diagnostics:perf68['ai']+=perf_counter()-ai_start
        for fighter in self.fighters+[s for s in self.bears if is_shadow(s)]:
            if getattr(fighter,"pve_robot",False) or getattr(fighter,"rebuild_timer",0)>0:continue
            if fighter.alive and fighter.name=="모티스" and fighter.mortis_left>0 and getattr(fighter,'spark_root_left',0)<=0:
                step=min(fighter.mortis_left,fighter.mortis_speed*dt); before=fighter.pos.copy(); delta=fighter.mortis_dir*step
                if fighter.mortis_bat:
                    fighter.pos+=delta; fighter.pos.x=clamp(fighter.pos.x,ARENA.left+fighter.radius,ARENA.right-fighter.radius)
                    fighter.pos.y=clamp(fighter.pos.y,ARENA.top+fighter.radius,ARENA.bottom-fighter.radius)
                    fighter.invulnerable_timer=max(fighter.invulnerable_timer,dt*2)
                    for enemy in self.fighters+self.bears:
                        if enemy.alive and enemy.team!=fighter.team and enemy not in fighter.mortis_hits and segment_dist(enemy.pos,before,fighter.pos)<=fighter.radius+enemy.radius:
                            fighter.mortis_hits.add(enemy);heal_fighter(fighter,enemy.hurt(1520,fighter),reason="lifesteal")
                else:
                    radius=movement_radius(fighter);end=clamp_actor(before+delta,radius)
                    hit,_=movement_sweep(before,end,radius,self.obstacles)
                    fighter.pos=end if hit is None else before.lerp(end,max(0.,hit-.0001/max(step,.0001)))
                    melee_objectives(fighter,before,fighter.pos,30,fighter.damage*(1.05 if fighter.hyper_dash else 1)*getattr(fighter,'gear_dash_damage',1.),fighter.mortis_hits)
                    if fighter.ghost_path is not None:fighter.ghost_path.end=fighter.pos.copy()
                    for enemy in self.fighters+self.bears:
                        if enemy.alive and enemy.team!=fighter.team and enemy not in fighter.mortis_hits and distance(fighter.pos,enemy.pos)<=30+enemy.radius:
                            fighter.mortis_hits.add(enemy)
                            if enemy.hurt(fighter.damage*(1.05 if fighter.hyper_dash else 1)*getattr(fighter,'gear_dash_damage',1.),fighter)>0:normal_charge(fighter,20.025)
                fighter.mortis_left=max(0,fighter.mortis_left-step)
                if not fighter.mortis_bat and distance(before,fighter.pos)<step*.8:fighter.mortis_left=0
                if fighter.mortis_left<=0:fighter.ghost_path=None
                if fighter.mortis_left<=0 and fighter.mortis_bat:
                    if circle_hits_obstacle(fighter.pos,movement_radius(fighter),self.obstacles):fighter.pos=recover_actor_position(fighter.pos,movement_radius(fighter),self.obstacles)
                    fighter.mortis_bat=False;fighter.invulnerable_timer=fighter.respawn_protection
            if fighter.alive and fighter.dash_timer > 0 and fighter.dash_damage > 0:
                for enemy in self.fighters + self.bears:
                    if enemy.alive and enemy.team != fighter.team and enemy not in fighter.dash_hits and distance(fighter.pos, enemy.pos) <= fighter.radius + enemy.radius + 12:
                        enemy.hurt(fighter.dash_damage, fighter); fighter.dash_hits.add(enemy)
            fighter.resolve_super_landing( self.fighters, self.bears )
        if self.mode=='바운티' and blue_star_holder is None:
            for f in self.fighters:
                if f.alive and distance(f.pos,ARENA.center)<30:
                    blue_star_holder=f;blue_star_team=f.team;break
        # Actors are non-solid to one another. Terrain and attack hitboxes remain solid.
        if self.mode=="연습장":
            for f in self.fighters[1:]:
                if not f.alive and not revive_pending(f):f.reset_target()
        for bear in self.bears[:]:
            if is_shadow(bear):tick_shadow_ai(bear,dt,self.fighters,self.bears,self.projectiles,self.obstacles)
            elif not fear_step(bear,dt,self.obstacles):bear.update(self.fighters, dt, self.obstacles)
        tick_damian127(self.fighters,self.bears,self.obstacles,dt)
        self.bears[:]=[b for b in self.bears if b.alive]
        shot_start=perf_counter() if diagnostics else 0.
        survivors=[]; projectile_fighters=self.fighters
        # Child shots (poison, delayed fields, etc.) start on the next simulation tick.
        pending_count=len(self.projectiles)
        for shot_index127 in range(pending_count):
            shot=self.projectiles[shot_index127]
            if not isinstance(shot,(ChesterProjectile,ChesterPoisonFan,ChesterPoison,ChesterObjectivePoison,ChesterBomb,ChesterField,ChesterDelayedField,SparkTrail,DamianPunch129,Projectile,PocoWave,BottleField,PiperBullet,PiperGrenade,NewCombatShot,MegShot,StarNovaOrb,SiriusShot,DougHotdog,TrainingShot,RobotBullet,BossLob)) and hit_objective(shot, self.objectives, self.cubes, dt):continue
            if shot.update(dt,self.obstacles,projectile_fighters,self.bears):survivors.append(shot)
        self.projectiles[:]=survivors+self.projectiles[pending_count:]
        if diagnostics:perf68['shots']+=perf_counter()-shot_start
        for mine in current_mines[:]:
            if not mine.update(self.fighters,self.bears,dt):
                current_mines.remove(mine)
        for f in self.fighters:clear_poco_status(f)
        if self.ball is not None and self.ball.owner is not None and self.ball.owner.knockback_timer>0:drop_knocked_ball(self.ball.owner)
        for totem in current_totems:
            totem.update(self.fighters, dt)
        current_totems[:] = [ t for t in current_totems if t.alive ]
        current_effects[:] = [ effect for effect in current_effects if effect.update(dt) ]
        current_popups[:] = [ popup for popup in current_popups if popup.update(dt) ]

# ===== src/core/match_rules.py =====
class MatchRules:
    """MatchContext behavior component; shared engine state is resolved at build time."""
    def update_mode_rules(self, dt):
        global active_ball
        if self.mode in NEW_MODES:
            self.extra_rules.tick(self,dt);return
        if self.mode == "젬 그랩":
            self.gem_spawn_timer -= dt
            if self.gem_spawn_timer <= 0:
                angle = random.random() * math.tau; radius = random.randint(18, 78)
                pos = pygame.Vector2(500, 365) + pygame.Vector2( math.cos(angle), math.sin(angle) ) * radius
                pos = find_free_position(pos, 11, self.obstacles)
                if pos is not None:
                    self.gems.append(Gem(pos))
                self.gem_spawn_timer = 5.0
            for gem in self.gems[:]:
                for fighter in self.fighters:
                    if (
                        fighter.alive
                        and distance(gem.pos, fighter.pos) < 27
                    ):
                        fighter.gems += 1; gem.alive = False
                        break
                if not gem.alive:
                    self.gems.remove(gem)
            team_gems = [ sum(f.gems for f in self.fighters if f.team == t and f.alive) for t in (0, 1) ]
            leader = gem_leader(team_gems)
            if leader != self.gem_winner:
                self.gem_winner = leader; self.gem_countdown = 15.0 if leader is not None else 0.0
            elif leader is not None:
                self.gem_countdown = max(0.0, self.gem_countdown - dt)
                if self.gem_countdown <= 0:
                    self.game_over = True; self.result = "블루 팀 승리!" if leader == 0 else "레드 팀 승리!"
        if self.mode in SHOWDOWN_MODES:
            if not self.no_opponents:self.storm_time += dt
            storm_state['rings']=0 if self.no_opponents else storm_rings73(self.mode,self.storm_time)
            tick_storm_damage126((*self.fighters, *self.bears),dt)
        if self.mode in ("쇼다운", "듀오 쇼다운", "하이스트", "핫존", "바운티"):
            outcome = update_objectives(self.mode, self.objectives, self.fighters, self.cubes, self.dead_seen, dt, self.score)
            if outcome is not None:
                self.game_over = True; self.result = "블루 팀 승리!" if outcome == 0 else "레드 팀 승리!"
        if self.mode in ("쇼다운", "듀오 쇼다운"):
            for cube in self.cubes:
                if not cube.alive:
                    continue
                for fighter in self.fighters:
                    if (
                        fighter.alive
                        and distance(cube.pos, fighter.pos) < 28
                    ):
                        cube.alive = False
                        recipients = ([f for f in self.fighters if f.alive and f.team==fighter.team] if self.mode=="듀오 쇼다운" else [fighter])
                        for member in recipients:
                            grant_showdown_cube(member)
                        break
            self.cubes[:]=[c for c in self.cubes if c.alive]
            alive = [f for f in self.fighters if f.alive or revive_pending(f)]
            alive_teams={f.team for f in alive}
            if self.player.team not in alive_teams and storm_state['rank'] is None:storm_state['rank']=len(alive_teams)+1
            if len(alive_teams) <= 1 and not self.no_opponents:
                self.game_over = True
                self.result = ( ("듀오 쇼다운 우승!" if self.mode=="듀오 쇼다운" else "쇼다운 우승!") if alive and alive[0].team == self.player.team else "패배!" )
        elif self.mode == "브롤 볼":
            self.ball.update(self.fighters, dt, self.obstacles)
            if self.ball.goal_reached():
                scoring_team = 1 if self.ball.pos.x < ARENA.left - 8 else 0
                self.score[scoring_team] += 1; self.ball = spawn_ball(self.obstacles);active_ball=self.ball
                for f in self.fighters:
                    f.hp = f.max_hp; f.alive = True
                    f.pos = find_free_position( ( 220 if f.team == 0 else 780, 220 + random.randint(0, 250) ), movement_radius(f), self.obstacles, self.fighters, f ) or pygame.Vector2( 220 if f.team == 0 else 780, 350 )
                    f.heal_delay = 0; f.stun_timer = 0; f.el_combo_hits = 0; f.bo_shots.clear(); f.dash_damage = 0
                    f.burn_timer = 0; f.knockback_timer = 0; f.jump_timer = 0; f.jump_height = 0; f.jump_landing_pending = False
                    clear_round_protection(f)
                self.respawn_timers.clear(); current_effects.clear(); current_popups.clear(); self.projectiles.clear(); self.aim_buttons.clear()
                current_mines.clear();current_totems.clear();fire_zones.clear();ghosts.clear();ghost_visuals.clear();clear_damian_walls127(self.obstacles)
            if max(self.score) >= 2 or (self.overtime and self.score[0] != self.score[1]):
                self.game_over = True; self.result = ( "블루 팀 승리!" if self.score[0] > self.score[1] else "레드 팀 승리!" )
        elif self.mode in ROUND_MODES and self.round_pause <= 0 and not self.no_opponents:
            self.knockout_time+=dt
            storm_state['rings']=storm_rings73(self.mode,self.knockout_time)
            tick_storm_damage126((*self.fighters, *self.bears),dt)
            blue_alive = any( (f.alive or revive_pending(f)) and f.team == 0 for f in self.fighters )
            red_alive = any( (f.alive or revive_pending(f)) and f.team == 1 for f in self.fighters )
            if not blue_alive or not red_alive:
                winner = 0 if blue_alive else 1 if red_alive else None
                if winner is None and self.mode=='1대1':
                    self.round_pause=1.5;self.knockout_time=0.;storm_state['rings']=0;self.result='동시 탈락 · 라운드 재경기'
                elif winner is None:
                    winner=1;self.score[winner]+=1
                else:self.score[winner]+=1
                if winner is not None and self.score[winner] >= 2:
                    self.game_over = True; self.result = ( "블루 팀 최종 승리!" if winner == 0 else "레드 팀 최종 승리!" )
                elif winner is not None:
                    self.round_pause = 1.5; self.knockout_time=0.; storm_state['rings']=0; self.round_number += 1; self.result = ( f"{('블루' if winner == 0 else '레드')} 팀 라운드 승리!" )

# ===== src/core/match_render.py =====
class MatchRender:
    """MatchContext behavior component; shared engine state is resolved at build time."""
    def render_frame(self, frame_dt):
        global screen, camera_rect
        dt=frame_dt;render_start=perf_counter()
        self.spectator=select_spectator(self.player,self.fighters,self.spectator)
        if self.player.alive:self.spectator_clock=0.
        elif self.spectator_auto and not self.game_over and not self.paused:
            self.spectator_clock+=dt
            if self.spectator_clock>=4.:
                self.spectator_clock=0.;self.spectator=select_spectator(self.player,self.fighters,self.spectator,1)
        self.player._spectator_auto120=self.spectator_auto
        camera_target=self.spectator if self.spectator is not None else self.player
        camera_rect=follow_camera(camera_target,dt)
        if not self.auto_aim or (isinstance(self.ball,BasketBall) and self.ball.owner is self.player):self.mouse=world_mouse(pygame.mouse.get_pos())
        render_view=camera_rect.inflate(180,180)
        screen=world_surface;screen.set_clip(camera_rect);screen.blit(static_terrain(self.obstacles,self.mode),camera_rect.topleft,camera_rect)
        live_fighter_positions = [f.pos for f in self.fighters if f.alive]
        if storm_state['rings']>0:draw_storm_view(camera_rect,storm_state['rings'])
        for obstacle in self.obstacles:
            if not render_view.colliderect(obstacle.rect):continue
            if obstacle.kind=='water' and graphics_level:draw_water_glint(obstacle)
            if graphics_level!=0 and obstacle.bush and any(obstacle.rect.collidepoint(pos) for pos in live_fighter_positions):
                smooth_draw132.line(screen,(85,180,85),obstacle.rect.midbottom,(obstacle.rect.centerx+int(8*math.sin(self.elapsed*18)),obstacle.rect.centery),3)
        for cube in self.cubes:
            if render_view.collidepoint(cube.pos):cube.draw()
        if self.mode=='연습장':
            a,b=pygame.Vector2(135,350),pygame.Vector2(375,350)
            for x in range(150,365,22):smooth_draw132.line(screen,(236,190,95),(x,350),(x+10,350),2)
            draw_text('치유 / 부활 / 피격 테스트 · 2초마다 2000',255,420,WHITE,SMALL,True)
        draw_objectives(self.mode, self.objectives, self.score)
        if self.extra_rules:self.extra_rules.draw_world(self)
        if self.mode == "젬 그랩":
            smooth_draw132.circle(screen, (65, 35, 95), (500, 365), 31 ); smooth_draw132.circle(screen, (175, 90, 225), (500, 365), 24, 4 )
            smooth_draw132.circle(screen, (35, 20, 55), (500, 365), 17 )
            for gem in self.gems:
                if render_view.collidepoint(gem.pos):gem.draw()
        if self.player.alive and not fear_active(self.player) and not self.player.rebuild_timer and not self.player.lift_timer and not self.game_over and not self.paused and self.countdown <= 0:
            if 3 in self.aim_buttons and self.player.super_charge >= 100 and (sirius_ready(self.player) or (self.ball and self.ball.owner is self.player)):
                if self.player.name!='더그' or (self.ball and self.ball.owner is self.player) or pygame.time.get_ticks()-getattr(self,'right_press_at',0)>=DOUG_TAP_MS:
                    draw_aim_guide(self.player, self.mouse, True, self.ball, self.fighters, self.bears)
            elif 1 in self.aim_buttons and (getattr(self,'spark_aim_orb',None) is None or spark_held(self.player,self.projectiles) is self.spark_aim_orb):
                draw_aim_guide(self.player, self.mouse, False, self.ball, self.fighters, self.bears)
        if self.auto_aim and self.player.alive and self.auto_target is not None and self.auto_target.alive and visible_to(self.player,self.auto_target) and render_view.collidepoint(self.auto_target.pos):
            smooth_draw132.circle(screen,(255,239,151),self.auto_target.pos,self.auto_target.radius+10,1)
        if self.mode=="바운티":
            if blue_star_holder is None:draw_text("★",ARENA.centerx,ARENA.centery,(125,220,255),BIG,True)
            elif blue_star_holder.alive:draw_text("★",blue_star_holder.pos.x,blue_star_holder.pos.y-96,(125,220,255),FONT,True)
        for mine in current_mines:
            if render_view.collidepoint(mine.pos) and (mine.team==self.player.team or hasattr(mine,"trigger") or getattr(mine,"flight",0)>0): mine.draw()
        for totem in current_totems:
            if render_view.collidepoint(totem.pos):totem.draw()
        for zone in fire_zones:
            if fire_visible68(zone,render_view):zone.draw()
        draw_ghosts()
        for effect in current_effects:
            if effect_visible(effect,render_view):effect.draw()
        for f in self.fighters:
            if f.alive and f.windmill>0:draw_windmill(f)
        projectile_view=render_view
        for shot in self.projectiles:
            if shot_visible68(shot,projectile_view):shot.draw()
        for owner in self.fighters:
            if owner.name=='시리우스' and owner.alive and owner.team==self.player.team and owner.shadow_controller.living() and owner.shadow_controller.destination is not None:
                q=owner.shadow_controller.destination;smooth_draw132.circle(screen,(172,100,235),q,16,2);smooth_draw132.line(screen,(222,175,255),q+(-7,0),q+(7,0),2);smooth_draw132.line(screen,(222,175,255),q+(0,-7),q+(0,7),2)
        for f in self.fighters:
            if revive_pending(f) and render_view.collidepoint(f.pos):f.revive_status.draw(f)
        observer=camera_target
        # Depth-sort sprites by their ground position, not by creation order.
        for actor in sorted((a for group in (self.bears,self.fighters) for a in group if a.alive and render_view.collidepoint(a.pos)),key=lambda a:a.pos.y):
            if isinstance(actor,TrainingRobot) or visible_to(observer,actor):
                draw_actor68(actor,self.accumulator/SIM_DT68)
        if self.spectator is not None:
            smooth_draw132.ellipse(screen,(255,226,124),(round(self.spectator.pos.x)-24,round(self.spectator.pos.y)-8,48,20),2)
        if self.ball:
            self.ball.draw()
        for popup in current_popups:
            if render_view.collidepoint(popup.pos):popup.draw()
        world_surface.set_clip(None);screen=display_surface
        view_source=world_surface.subsurface(camera_rect)
        message=''
        if self.mode=='브롤 볼':
            self.replay_sample+=dt
            if replay_enabled68() and self.replay_sample>=.12 and not self.game_over and self.replay_until<=0:
                self.replay_sample=0;self.replay_frames.append(goal_replay_frame131(view_source))
            if not self.game_over and tuple(self.score)!=self.last_score:
                self.last_score=tuple(self.score);self.replay_play=list(self.replay_frames) if replay_enabled68() else [];self.replay_until=len(self.replay_play)*.12;self.replay_frames.clear()
            if self.replay_until>0 and self.replay_play:
                idx=min(len(self.replay_play)-1,max(0,int(len(self.replay_play)-self.replay_until/.12)))
                view_source=self.replay_play[idx];self.replay_until=max(0,self.replay_until-dt);message='GOAL! REPLAY'
        render_battle_view(view_source)
        if not self.player.alive and not self.game_over:
            if revive_pending(self.player):draw_doug_revive_transition(self.player.revive_status.pending)
            else:
                v=battle_view();screen.blit(spectator_tint73(v.size),v.topleft)
        if not battle_hud_hidden:
            if self.countdown>0:message='BRAWL!' if self.countdown<.7 else f'시작까지 {math.ceil(self.countdown)}초'
            elif self.mode in ROUND_MODES and self.round_pause>0:message=self.result
            elif self.mode=='젬 그랩' and self.gem_winner is not None:message=f"{'블루' if self.gem_winner==0 else '레드'} 승리까지 {max(0,self.gem_countdown):.1f}초"
            elif self.overtime:message='연장전 · 골든 골'
            elif self.player.rebuild_timer>0:message=f"재구축 {self.player.rebuild_timer:.1f}초"
            elif self.player.alive and self.player.invulnerable_timer>0:message=f'무적 {self.player.invulnerable_timer:.1f}초'
            elif self.mode=='연습장':message='H 자원 충전 · 왼쪽 사격 구역에서 피격 / 회복 테스트'
            draw_battle_hud(self.player,self.fighters,self.mode,self.score,self.objectives,self.elapsed,self.auto_aim,self.overtime,self.round_number,self.respawn_timers,self.spectator,message,self.steps,len(self.projectiles),end_countdown70(self.mode,self.elapsed,self.overtime,self.gem_winner,self.gem_countdown))
        if self.extra_rules and not battle_hud_hidden:self.extra_rules.draw_hud(self)
        if self.player.alive and not self.game_over:draw_fear_screen(self.player)
        if self.game_over and not self.result_ready125():
            ui_card((265,299,470,102),(29,45,87),False,18)
            ui_label('경기 종료!',500,350,UI_GOLD,UI_HERO)
        elif self.game_over:
            if not self.rewarded:
                profile['_last_reward']={'xp':0,'coins':0,'road':0,'delta':0,'rank':''}
                reward5(self.player,self.result); self.rewarded=True; save_profile()
            ui_result_screen(self.player,self.fighters,self.result,self.mode,self.result_page)
            if self.extra_rules:self.extra_rules.draw_result(self)
        elif self.paused:ui_pause_screen()
        elif self.countdown>0:
            MatchIntro.draw(self.player,self.fighters,self.mode,self.countdown)
        perf68['render']=perf_counter()-render_start

# ===== src/core/match_context.py =====
class MatchContext(MatchInput, MatchSimulation, MatchRules, MatchRender):
    """Owns one match's lifecycle, input, fixed-step simulation and rendering.

    Existing combat helpers still access compatibility globals. The context binds
    those at match start; a single match can be active in this Pygame program.
    """
    def __init__(self, mode, brawler, gadget_choice=0):
        global battle_hud_hidden, camera_rect, active_mode, active_objectives, active_ball, active_fighters, active_gems, active_cubes, shake_until, blue_star_team, blue_star_holder
        self.mode = mode
        configure_world(mode)
        active_mode=self.mode; battle_hud_hidden=False; camera_rect=pygame.Rect(0,0,WIDTH,HEIGHT); shake_until=0; blue_star_team=None; blue_star_holder=None
        storm_state.update(rings=0,rank=None)
        self.fighters, self.player, self.obstacles, self.projectiles, self.bears, self.cubes, self.ball = create_game( self.mode, brawler, gadget_choice )
        self.training_spawn=self.player.pos.copy() if mode=="연습장" else None
        self.no_opponents=not any(f.team!=self.player.team for f in self.fighters)
        self.player.practice71=(self.no_opponents and self.mode not in PVE_MODES) or self.mode=="연습장"
        self.score = [0, 0]; self.game_over = False; self.finished_at125=None; self.result = ""; self.round_number = 1; self.round_pause = 0.0; self.storm_time = 0; self.knockout_time=0.; self.gems = []
        self.gem_spawn_timer = 5.0; self.gem_countdown = 0.0; self.gem_winner = None; self.respawn_timers = {}
        self.objectives = make_objectives(self.mode, self.obstacles, self.fighters)
        active_objectives=self.objectives; active_fighters=self.fighters; active_gems=self.gems; active_cubes=self.cubes; active_ball=self.ball
        self.dead_seen = set(); self.replay_until=0; self.replay_play=[]; self.replay_sample=0; self.last_score=(0,0)
        self.auto_aim = False; self.paused = False; self.elapsed = 0.0; self.countdown = 3.0; self.rewarded = False; self.aim_buttons = set(); self.spark_aim_orb=None; self.right_press_at=0; self.overtime = False
        self.spectator=None;self.spectator_auto=False;self.spectator_clock=0.;self.auto_target=None
        self.extra_rules=ExtraRules(self) if mode in NEW_MODES else None
        self.accumulator=0.;reset_perf68();self.replay_frames=deque(maxlen=25)
        self.result_page=0
    def result_ready125(self):
        return self.game_over and self.finished_at125 is not None and pygame.time.get_ticks()-self.finished_at125>=1000
    def run(self):
        while True:
            raw_dt=clock.tick(BATTLE_FPS)/1000.
            frame_dt=min(raw_dt,.10)
            frame_start=perf_counter();perf68['ai']=0.;perf68['shots']=0.
            combat_dt=frame_dt
            if not self.paused and not self.game_over and self.replay_until<=0:
                combat_dt=max(0.,frame_dt-self.countdown)
                self.countdown=max(0.,self.countdown-frame_dt)
            exit_match, outcome = self.handle_input()
            if exit_match:
                return outcome
            self.simulate_frame(combat_dt)
            if self.game_over and self.finished_at125 is None:
                self.finished_at125=pygame.time.get_ticks();self.aim_buttons.clear();self.spark_aim_orb=None
                # End-of-match takes precedence over the goal replay.
                self.replay_until=0.;self.replay_play=[];self.last_score=tuple(self.score)
            self.render_frame(frame_dt)
            present_start = perf_counter()
            present()
            perf68['present'] = perf_counter() - present_start
            finish_perf68(raw_dt, perf_counter() - frame_start)

# ===== src/modes/objectives.py =====

ROUND_MODES = ("녹아웃", "1대1")
MODES = ["쇼다운", "녹아웃", "브롤 볼", "젬 그랩", "하이스트", "핫존", "바운티"]
def visible_to(observer, target):
    if observer.team==target.team or getattr(target,'reveal',0)>0 or getattr(target,'gear_reveal',{}).get(observer.team,0)>0:return True
    limit=150 if observer.name=='보' and observer.star==0 else 65
    d2=observer.pos.distance_squared_to(target.pos)
    if (limit==150 and d2<=limit*limit) or d2<65*65:return True
    return not any(r.collidepoint(target.pos) and not r.collidepoint(observer.pos) for r in bush_rects(current_obstacles))
def super_action(f, target, shots, fighters, bears, ball=None):
    if fear_active(f) or getattr(f,"rebuild_timer",0)>0 or not f.alive or is_floating(f) or f.stun_timer>0 or f.jump_timer>0 or getattr(f,"lift_timer",0)>0 or f.super_charge<100 or getattr(f,"silence_timer",0)>0: return
    if ball and ball.owner is f:
        ball.kick(f,target,boosted=True)
        if ball.owner is None:
            f.super_charge=0
        return
    f.use_super(target,shots,fighters,bears)
def pass_ball(ball,f,fighters):
    allies=[a for a in fighters if a.alive and a.team==f.team and a is not f]
    if allies and ball.owner is f:
        a=max(allies,key=lambda a:(a.pos.x-f.pos.x)*(1 if f.team==0 else -1)-distance(a.pos,f.pos)*.3)
        ball.kick(f,a.pos+getattr(a,"velocity5",pygame.Vector2())*.25)
def make_objectives(mode, obstacles, fighters):
    if mode=="로보 럼블":return [safe_object(0,ARENA.center,40000)]
    if mode=="하이스트":
        result=[safe_object(0,(ARENA.centerx,ARENA.bottom-150),80000,True),safe_object(1,(ARENA.centerx,ARENA.top+150),80000,True)]
        return result
    if mode=="핫존": return [dict(pos=pygame.Vector2(x,365),r=75) for x in (365,635)]
    if mode in ("쇼다운","듀오 쇼다운"):
        return showdown_boxes(obstacles,fighters)
    return []
def is_enemy_safe(owner,o):
    return active_mode in ('하이스트','로보 럼블') and o.get('square',False) and o.get('hp',0)>0 and o.get('team')!=owner.team

def apply_safe_burn(o,owner,duration):
    if not is_enemy_safe(owner,o):return
    if o.get('burn_left',0)<=0:o['burn_tick']=1.
    o['burn_left']=max(duration,o.get('burn_left',0));o['burn_owner']=owner

def tick_safe_burns(objs,dt):
    for o in objs:
        left=o.get('burn_left',0)
        if left<=0 or o.get('hp',0)<=0:continue
        step=min(dt,left);o['burn_left']=max(0.,left-step);o['burn_tick']-=step
        while o['burn_tick']<=1e-8:
            area_objective(o['burn_owner'],o,450);o['burn_tick']+=1.
        if o['burn_left']<=1e-8:o['burn_left']=0.;o.pop('burn_owner',None)

def damage_objective(o, damage):
    if o.get('shield', 0) > 0:
        return
    hp = max(0, o['hp'] - damage)
    if hp>0 and 'phase' in o and o['phase'] < 3:
        phase=o['phase']
        while o['phase']<3 and hp <= (60000,40000,20000)[o['phase']]:o['phase']+=1
        if o['phase']!=phase:o['shield']=3.;o['pulse']=True
    damage_popup128(o,o['hp']-hp)
    o['hp'] = hp
def update_objectives(mode,objs,fighters,cubes,seen,dt,score):
    if mode=='하이스트':
        for o in objs:
            if o['pulse']:
                o['pulse'] = False; add_effect(o['pos'], 120, (100, 205, 255), 0.5)
                for f in fighters:
                    if f.alive and f.team != o['team'] and distance(f.pos, o['pos']) <= 120:
                        delta = f.pos - o['pos']
                        d = delta.normalize() if delta.length_squared() else pygame.Vector2(1 if o['team']==0 else -1, 0)
                        f.pos = move_circle(f.pos, d * 90, movement_radius(f), current_obstacles)
            else:
                o['shield'] = max(0.0, o['shield'] - dt)
            if o['hp']<=0:return 1-o['team']
    if mode=='핫존':
        for t in (0,1):
            score[t]+=dt*3*sum(any(f.alive and f.team==t and distance(f.pos,o["pos"])<o["r"] for f in fighters) for o in objs)/len(objs)
            if score[t]>=100:return t
    for f in fighters:
        if f.alive: seen.discard(f)
        elif f not in seen and not revive_pending(f):
            seen.add(f)
            if mode in ('쇼다운','듀오 쇼다운'):
                count=cube_drop_count(f.cubes)
                for i in range(count):
                    angle=math.tau*i/count;offset=pygame.Vector2(math.cos(angle),math.sin(angle))*(0 if count==1 else min(48,12+count*2))
                    pos=recover_actor_position(f.pos+offset,9,current_obstacles)
                    cubes.append(PowerCube(pos))
            if mode=='바운티':
                score[1-f.team]+=getattr(f,"bounty",2); f.bounty=2
    if mode=='바운티' and max(score)>=20:return 0 if score[0]>=20 else 1
    return None
def draw_heist_safe_3d(o):
    x,y=map(round,o['pos']);blue=o['team']==0
    body=(53,127,218) if blue else (211,74,80);light=(104,186,249) if blue else (249,130,122)
    dark=(29,58,111) if blue else (111,38,51);gold=(249,194,66);ink=(45,36,54)
    r=pygame.Rect(x-30,y-30,60,60)
    smooth_draw132.rect(screen,ink,r,border_radius=8);smooth_draw132.rect(screen,dark,r.inflate(-4,-4),border_radius=6)
    smooth_draw132.rect(screen,body,(x-26,y-24,52,49),border_radius=5)
    smooth_draw132.polygon(screen,light,[(x-26,y-24),(x-19,y-28),(x+24,y-28),(x+27,y-24)])
    smooth_draw132.rect(screen,gold,(x-24,y-20,48,42),4,border_radius=6)
    for xx in (x-21,x+21):
        for yy in (y-16,y+18):smooth_draw132.circle(screen,(255,232,157),(xx,yy),2)
    smooth_draw132.circle(screen,ink,(x,y+1),15);smooth_draw132.circle(screen,gold,(x,y+1),12)
    smooth_draw132.circle(screen,(145,94,45),(x,y+1),8);smooth_draw132.circle(screen,(255,232,157),(x,y+1),4)
    for a in range(0,360,90):smooth_draw132.line(screen,(255,222,117),(x,y+1),pygame.Vector2(x,y+1)+pygame.Vector2(9,0).rotate(a),3)
    if o.get('burn_left',0)>0:smooth_draw132.rect(screen,(255,130,45),r,3,border_radius=8)
    if o.get('shield',0)>0:smooth_draw132.circle(screen,(100,205,255),(x,y),43,3)

def draw_objectives(mode,objs,score):
    for o in objs:
        p=o['pos']; r=o['r']
        if mode=='핫존':
            smooth_draw132.circle(screen,YELLOW,p,r,3)
            for t in (0,1): draw134.arc(screen,BLUE if t==0 else RED,(p.x-r+5*t,p.y-r+5*t,2*r-10*t,2*r-10*t),0,math.tau*min(1,score[t]/100),5)
        elif o['hp']>0:
            if mode=='하이스트':
                draw_heist_safe_3d(o)
                # Percentage is clearly above the safe; exact remaining HP is shown too.
                percent = o['hp'] / 800
                draw_text(f'{percent:.1f}%',p.x,p.y-r-43,YELLOW,SMALL,True)
                draw_text(f'HP {int(o["hp"]):,} / 80,000',p.x,p.y-r-26,WHITE,SMALL,True)
            elif mode=='로보 럼블' and o.get('square'):
                draw_heist_safe_3d(o);draw_text(f'{int(o["hp"]):,}',p.x,p.y-r-12,WHITE,SMALL,True)
            else:
                smooth_draw132.rect(screen,(160,105,55) if mode in ('쇼다운','듀오 쇼다운') else (65,145,245) if o['team']==0 else RED,(p.x-r,p.y-r,r*2,r*2),border_radius=5)
                draw_text(int(o['hp']),p.x,p.y-r-12,WHITE,SMALL,True)
            if o.get('shield',0)>0 and mode!='하이스트':
                smooth_draw132.circle(screen,(100,205,255),p,r+12,4); draw_text(f"무적 {o['shield']:.1f}초",p.x,p.y+r+20,WHITE,SMALL,True)

# ===== src/core/entry.py =====
def main():
    while True:
        mode,brawler,gadget_choice=menu()
        while run_game(mode,brawler,gadget_choice)=='retry':pass
# 4.0 extensions

# ===== src/save/profile.py =====
import json
from pathlib import Path
PROFILE = (Path(_test_home.name) if _SELF_TEST else Path.home()) / "arena_brawlers_profile.json"
def _arena_exception_hook(exc_type, exc_value, exc_traceback):
    """Save unexpected crashes to a text log while preserving console output."""
    try:
        base=Path(_test_home.name) if _SELF_TEST else Path.home()
        with (base/'arena_brawlers_crash.log').open('a',encoding='utf-8') as log:
            log.write('\n=== Arena Brawlers crash ===\n')
            traceback.print_exception(exc_type,exc_value,exc_traceback,file=log)
    except Exception:
        pass
    sys.__excepthook__(exc_type,exc_value,exc_traceback)

sys.excepthook=_arena_exception_hook

class ProfileStore:
    """Atomic JSON writes. Keep the previous valid file as a recovery copy."""
    @staticmethod
    def read(path, expected_type):
        for candidate in (path, path.with_name(path.name + '.bak')):
            try:
                data = json.loads(candidate.read_text(encoding='utf-8'))
                if isinstance(data, expected_type):
                    return data
            except (OSError, ValueError, TypeError):
                pass
        raise ValueError(f'No valid JSON at {path}')
    @staticmethod
    def _atomic_write(path, text):
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix=path.name + '.', suffix='.tmp', delete=False) as f:
                temporary = Path(f.name)
                f.write(text)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                try: temporary.unlink()
                except FileNotFoundError: pass
    @classmethod
    def write(cls, path, data):
        text = json.dumps(data)
        try:
            previous = path.read_text(encoding='utf-8')
            if not isinstance(json.loads(previous), type(data)):
                previous = None
        except (OSError, ValueError, TypeError):
            previous = None
        if previous is not None:
            cls._atomic_write(path.with_name(path.name + '.bak'), previous)
        cls._atomic_write(path, text)

try: profile = ProfileStore.read(PROFILE, dict)
except (OSError, ValueError): profile = {"trophies":0,"coins":0}
def save_profile():
    try:
        ProfileStore.write(PROFILE, profile)
        return True
    except (OSError, ValueError, TypeError) as exc:
        print(f'프로필 저장 실패: {exc}', file=sys.stderr)
        return False

# ===== src/data/legacy_loadouts.py =====
difficulty=1; star_choice=0
# Six-brawler balance integration. One tile = 30 pixels.
STAR_NAMES={'셸리':('쉘 쇼크','밴드에이드'),'모티스':('영혼 사냥','전속력 돌진'),'보':('독수리의 눈','곰 사냥'),'엘 프리모':('엘 푸에고','유성 러쉬'),'니타':('곰과 나','하이퍼 베어')}
STAR_DESCRIPTIONS={
    '셸리':('궁극기 명중 시 2초간 이동 속도 55% 감소','체력 40% 이하 피격 시 2,340 회복 (15초마다)'),
    '모티스':('적 브롤러 처치 시 최대 체력의 20% 회복','장거리 돌진 충전 시간 4.5초에서 2.5초로 감소'),
    '보':('수풀 속 적을 5타일 거리까지 감지','지뢰 넉백 대신 2초 기절'),
    '엘 프리모':('궁극기 명중 시 4초간 총 1,800 화상 피해','궁극기 착지 후 3초간 이동 속도 25% 증가'),
    '니타':('곰 공격 시 니타 1,092 회복 / 니타 공격 시 곰 1,094 회복','곰 공격 간격 0.6초에서 0.24초로 감소'),
}
GADGETS.update({'엘 프리모':[('보충제 던지기','돌진 후 적 넘기기'),('유성우 벨트','1초 투사체 방어')],'니타':[('곰 발톱','지연 기절'),('인조 모피','곰 피해 감소')],'셸리':[('빨리 감기','탄약 재장전 및 돌진'),('집중 사격','5초 사거리 강화')]})

# ===== src/graphics/aim_guides.py =====
@lru_cache(maxsize=4)
def mine_warning_surface(radius):
    c=radius+2;layer=pygame.Surface((2*c,2*c),pygame.SRCALPHA); draw134.circle(layer,(255,45,45,85),(c,c),radius)
    draw134.circle(layer,(255,70,70,230),(c,c),radius,3)
    return layer
def draw_ball_trajectory(ball,origin,heading,boosted,layer,edge):
    trace,goal=ball.predict(origin,heading,boosted,current_obstacles)
    pts=[p for p,_ in trace]
    if len(pts)<2:return
    draw134.lines(layer,(*edge[:3],75),False,pts,16)
    draw134.lines(layer,edge,False,pts,3)
    travelled=0.;next_mark=30.
    for (a,_),(b,bounce) in zip(trace,trace[1:]):
        length=a.distance_to(b)
        while length>1e-8 and next_mark<=travelled+length+1e-7:
            q=a.lerp(b,clamp((next_mark-travelled)/length,0.,1.))
            draw134.circle(layer,edge,q,3);next_mark+=30.
        travelled+=length
        if bounce:draw134.circle(layer,(255,155,70,255),b,6,2)
    end=pts[-1];draw134.circle(layer,edge,end,12,2)
    draw134.line(layer,edge,end+(-5,0),end+(5,0),2)
    draw134.line(layer,edge,end+(0,-5),end+(0,5),2)
    # Keep distance label inside the arena even when the path crosses a goal line.
    label=('GOAL · ' if goal else '')+f'{travelled/30:.1f}칸'
    img=outlined_text(SMALL,label,tuple(edge[:3]));r=img.get_rect(midbottom=(round(end.x),round(end.y)-15));r.clamp_ip(ARENA.inflate(-8,-8));layer.blit(img,r)

def draw_aim_guide(f, target, ultimate=False, ball=None, fighters=(), bears=()):
    if isinstance(ball,BasketBall) and ball.owner is f:
        ball.draw_preview(f.pos,direction(f.pos,target),ultimate);return
    origin = pygame.Vector2(f.pos); d = direction(origin, target); layer = effect_layer; layer.set_clip(None);layer.fill((0,0,0,0),camera_rect);layer.set_clip(ARENA.clip(camera_rect))
    rgb = (255,220,55) if ultimate else (255,255,255); fill, edge = (*rgb,48), (*rgb,205)
    def poly(points):
        pts=[(round(p.x),round(p.y)) for p in points]
        if len(set(pts))>=3:
            draw134.polygon(layer,fill,pts); draw134.polygon(layer,edge,pts,2)
    def ray(v,length,blocked=True,padding=0,block_water=False,steel_only=False):
        end=origin+v*length
        if blocked:
            t,_=first_wall_hit(origin,end,padding,current_obstacles,block_water,steel_only)
            if t is not None:return origin+v*(length*t)
        return end
    def strip(length,width,v=d,blocked=True,padding=0,block_water=False,cap=False,steel_only=False):
        end=ray(v,length,blocked,padding,block_water,steel_only);side=pygame.Vector2(-v.y,v.x)*width/2
        poly([origin+side,end+side,end-side,origin-side])
        if cap and padding>0:
            draw134.circle(layer,fill,end,round(padding));draw134.circle(layer,edge,end,round(padding),1)
    def fan(length,spread,blocked=True,padding=0,steel_only=False):
        poly([origin]+[ray(d.rotate(-spread+2*spread*i/32),length,blocked,padding,False,steel_only) for i in range(33)])
    def circle(pos,r):
        draw134.circle(layer,fill,pos,r); draw134.circle(layer,edge,pos,r,2)
    def arc(pos):
        side=pygame.Vector2(-d.y,d.x)
        for i in range(0,20,2):
            def pt(t): return origin+(pos-origin)*t+side*(math.sin(math.pi*t)*25)
            draw134.line(layer,edge,pt(i/20),pt((i+1)/20),2)
    n=f.name; length=f.attack_range
    if ball is not None and (ball.owner is f or (not ultimate and ball.owner is None and distance(ball.pos,f.pos)<55 and not (ball.last_kicker is f and ball.pickup_lock>0))):
        layer.set_clip(ARENA.inflate(28,0))
        draw_ball_trajectory(ball,origin,d,ultimate,layer,edge)
    elif not ultimate:
        if n=='서지':
            if f.star==0 and not is_shadow(f):
                for i,(a,b) in enumerate(surge_reflection_path128(origin,d,length,current_obstacles)):
                    delta=b-a
                    if delta.length_squared()<1e-10:continue
                    v=delta.normalize();side=pygame.Vector2(-v.y,v.x)*10.05
                    poly([a+side,b+side,b-side,a-side]);draw134.line(layer,edge,a,b,2)
                    if i:draw134.circle(layer,(255,220,100,235),a,6,2)
                    draw134.circle(layer,edge,b,3,1)
            else:strip(length,20.1,padding=10.05,cap=True)
        elif n=='데미안':strip(length,60.,blocked=True)
        elif n=='스파크':
            held=spark_held(f,current_new_shots)
            if held is None:
                if spark_live_orb(f,current_new_shots) is None:strip(spark_initial_range(f),18,padding=9,cap=True)
            elif held.turns<held.max_turns:
                origin=held.pos;d=direction(origin,target);strip(held.redirect_range(),18,d,padding=9,cap=True)
        elif n=='체스터':
            for angle in chester_angles(f.chester_stack,hyper_on(f)):strip(length,CHESTER_BELL_WIDTH,d.rotate(angle),padding=CHESTER_BELL_WIDTH/2,cap=True)
        elif n=='더그':circle(origin,DOUG_RANGE)
        elif n=='시리우스':
            strip(SIRIUS_RANGE,SIRIUS_RADIUS*2,padding=SIRIUS_RADIUS,cap=True);pos=bounded_point(aimed_point(f,target,SIRIUS_RANGE));arc(pos);circle(pos,SIRIUS_BOMB_RADIUS)
        elif n=='셸리':
            spread=5 if f.gadget_timer>0 else 15
            for a in (-spread,-spread/2,0,spread/2,spread):strip(length*(10/7.67 if f.gadget_timer>0 else 1),10,d.rotate(a),padding=5,cap=True)
        elif n=='보':
            for angle in ((-7.5,-2.5,2.5,7.5) if hyper_on(f) else (-7.5,0,7.5)): strip(length,14,d.rotate(angle),padding=7,cap=True)
        elif n=='모티스': strip(length,60,padding=f.radius,block_water=True)
        elif n=='엘 프리모': strip(length*(1.25 if hyper_on(f) else 1),75 if hyper_on(f) else 60,blocked=True)
        elif n=='니타': strip(length*(1.25 if hyper_on(f) else 1),62 if hyper_on(f) else 50,padding=31 if hyper_on(f) else 25,cap=True)
        elif n=='포코': fan(length,90 if hyper_on(f) else 32.5)
        elif n=='발리':
            pos=barley_pattern(f,target)[0];arc(pos);circle(pos,60)
        elif n=='파이퍼':strip(369 if getattr(f,'piper_homing',False) else 300,20,padding=10,cap=True)
        elif n=='미나':
            stage=getattr(f,'mina_stage',0)
            if stage==2:fan(140.1,32.5,padding=0)
            else:strip(MINA_RANGES[stage],MINA_WIDTHS[stage]*2,padding=MINA_WIDTHS[stage],cap=True)
        elif n=='메그':
            if f.meg_mech:
                for v,offset in meg_mech_rays(d):
                    side=pygame.Vector2(-v.y,v.x); start=origin+offset; end=start+v*219.9
                    t,_=first_wall_hit(start,end,5,current_obstacles)
                    if t is not None:end=start+(end-start)*t
                    poly([start+side*5,end+side*5,end-side*5,start-side*5])
                    draw134.circle(layer,edge,end,5,1)
            else:strip(270,30,padding=15,cap=True)
        elif n=='스타 노바':
            if f.nova_form_timer>0:fan(110.1,67.5)
            else:
                side=pygame.Vector2(-d.y,d.x)*NOVA_BOLT_RADIUS
                for offset in NOVA_BOLT_OFFSETS:
                    start=nova_bolt_origin(origin,d,offset);end=start+d*NOVA_BOLT_RANGE
                    t,_=first_wall_hit(start,end,NOVA_BOLT_RADIUS,current_obstacles)
                    if t is not None:end=start+(end-start)*t
                    poly([start+side,end+side,end-side,start-side])
                    draw134.circle(layer,edge,end,round(NOVA_BOLT_RADIUS),1)
        elif n=='에드거':
            if hyper_on(f):strip(120,60,padding=30,cap=True)
            strip(60,60,padding=30,cap=True)
    elif n in ('서지','데미안'):
        reach=(159.9 if hyper_on(f) else 80.1) if n=='서지' else 180.
        pos=bounded_point(aimed_point(f,target,reach));arc(pos);circle(pos,69.9 if n=='서지' else 150.)
    elif n=='스파크':
        held=spark_held(f,current_new_shots)
        if held is not None:
            for center in held.burst_centers():circle(center,SPARK_SUPER_RADIUS)
    elif n=='체스터':
        kind=chester_kind(f)
        if kind in (0,5):
            pos=bounded_point(aimed_point(f,target,189.9));arc(pos);circle(pos,60)
            if kind==5:circle(pos,180);circle(pos,90)
        elif kind==1:strip(260.1,30,padding=15,cap=True)
        elif kind==2:fan(170.1,25)
        elif kind==3:circle(origin,90)
        else:circle(origin,25)
    elif n=='더그':strip(DOUG_SUPER_RANGE,DOUG_SUPER_RADIUS*2,blocked=False,cap=True,padding=DOUG_SUPER_RADIUS)
    elif n=='시리우스':
        if sirius_ready(f):pos=bounded_point(aimed_point(f,target,300),20);arc(pos);circle(pos,35)
    elif n=='스타 노바':strip(129.9,2*f.radius,padding=f.radius,block_water=True)
    elif n=='메그':
        if f.meg_mech:fan(199.8 if hyper_on(f) else 129.9,75)
        else:circle(origin,90)
    elif n=='미나':
        if not hyper_on(f):strip(210,80.1,d,padding=40.05,cap=True)
        else:
            for angle in (-28.35,0,28.35):
                segments=preview_reflections(origin,d.rotate(angle),210,40.05,current_obstacles)
                for i,(a,b) in enumerate(segments):
                    delta=b-a
                    if delta.length_squared()<1e-8:continue
                    v=delta.normalize();side=pygame.Vector2(-v.y,v.x)*40.05
                    poly([a+side,b+side,b-side,a-side])
                    draw134.line(layer,edge,a,b,2)
                    if i:
                        draw134.circle(layer,(218,168,255,255),a,5,2)
                        tip=a+v*min(18.,delta.length()*.8)
                        draw134.line(layer,edge,tip,tip-v*6+v.rotate(90)*4,2)
                        draw134.line(layer,edge,tip,tip-v*6-v.rotate(90)*4,2)
                    draw134.circle(layer,edge,b,3,1)
    elif n=='에드거':
        pos=aimed_point(f,target,200.1);arc(pos);circle(pos,90 if f.star==0 else 18)
    elif n=='발리':
        for pos in barley_pattern(f,target,True,hyper_on(f)):arc(pos);circle(pos,90 if hyper_on(f) else 60)
    elif n=='파이퍼':
        pos=bounded_point(aimed_point(f,target,260.1),f.radius+2)
        if not hyper_on(f):pos=find_free_position(pos,movement_radius(f),current_obstacles,None,None,110)
        if pos is not None:arc(pos);circle(pos,90 if hyper_on(f) else 18)
        for i in range(6 if hyper_on(f) else 4):circle(bounded_point(origin+pygame.Vector2(35,0).rotate(i*360/(6 if hyper_on(f) else 4))),60)
    elif n=='포코': fan(279.9,32.5,False)
    elif n=='셸리':
        for i in range(9):strip(230.1,20,d.rotate((i-4)*5.625*(1.33 if hyper_on(f) else 1)),padding=10,cap=True,steel_only=True)
    elif n=='모티스': strip(300,80,blocked=False)
    elif n=='엘 프리모':
        pos=origin+d*min(270,distance(origin,target)); pos.x=clamp(pos.x,ARENA.left+f.radius,ARENA.right-f.radius); pos.y=clamp(pos.y,ARENA.top+f.radius,ARENA.bottom-f.radius)
        pos=find_free_position(pos,movement_radius(f),current_obstacles,None,None,110)
        if pos is not None: arc(pos); circle(pos,90)
    elif n=='니타':
        pos=find_free_position(origin+d*min(150,distance(origin,target)),ACTOR_MOVE_RADIUS,current_obstacles,list(fighters)+list(bears),None,180)
        if pos is not None: arc(pos); circle(pos,28 if hyper_on(f) else 22)
    elif n=='보':
        pos=origin+d*min(260.1,distance(origin,target)); arc(pos)
        count=5 if hyper_on(f) else 3
        for i in range(count):
            q=pos+pygame.Vector2(30,0).rotate(i*360/count); q.x=clamp(q.x,ARENA.left+12,ARENA.right-12); q.y=clamp(q.y,ARENA.top+12,ARENA.bottom-12); circle(q,60)
    layer.set_clip(None); screen.blit(layer,(0,0))
# 4.1 presentation and combat upgrades

# ===== src/graphics/debris.py =====
class Debris:
    def __init__(self,pos):
        self.pos=pygame.Vector2(pos); self.vel=pygame.Vector2(random.uniform(-100,100),random.uniform(-140,60));self.life=.45
    def update(self,dt):
        self.life-=dt;self.pos+=self.vel*dt;self.vel.y+=240*dt;return self.life>0
    def draw(self): smooth_draw132.rect(screen,(180,120,75),(self.pos.x,self.pos.y,6,5))
def debris(pos):
    for _ in range(9):
        if len(current_effects)<160:current_effects.append(Debris(pos))
def animate(f,target,super=False):
    f.anim_until=pygame.time.get_ticks()+250;f.anim_dir=direction(f.pos,target);f.anim_super=super
    add_effect(f.pos,40 if super else 24,YELLOW if super else BRAWLERS[f.name]['color'],.22)
    if f.name in ('셸리','보','파이퍼','스파크') and not (super and f.name in ('보','파이퍼')):
        CombatVisuals.flash(f.pos+f.anim_dir*19,f.anim_dir,YELLOW if super else (255,220,130),'muzzle',super)

# ===== src/ai/basic.py =====
def ai_basic_combat(bot,fighters,bears,dt,obstacles,projectiles):
    if not bot.alive or bot.jump_timer>0:return
    if bot.dash_timer>0 or bot.knockback_timer>0:bot.move(0,0,dt,obstacles);return
    target=get_target(bot,fighters,bears)
    if not target:return
    d=distance(bot.pos,target.pos); retreat=getattr(bot,'retreating',False)
    bot.retreating=bot.hp<bot.max_hp*(.65 if retreat else .30)
    if bot.retreating or bot.ammo==0:
        bot_move_toward(bot,bot.pos+direction(target.pos,bot.pos)*140,dt,obstacles)
    else:
        preferred=bot.attack_range*(.65 if bot.name in ('모티스','엘 프리모') else .8)
        if d>preferred+12:bot_move_toward(bot,target.pos,dt,obstacles)
        elif d<preferred*.6 and bot.name not in ('모티스','엘 프리모'):bot_move_toward(bot,bot.pos+direction(target.pos,bot.pos)*90,dt,obstacles)
        if d<=bot.attack_range and ammo_attack120(bot,target,obstacles) and random.random()<dt*(.85,5,40)[difficulty]:bot.attack(lead68(bot,target),projectiles,fighters,bears)
    if bot.super_charge>=100 and d< (270 if bot.name=='엘 프리모' else max(150,bot.attack_range)) and not bot.retreating:bot.use_super(target.pos,projectiles,fighters,bears)
    if bot.gadget_cd<=0 and (bot.retreating or d<bot.attack_range*.6):bot.use_gadget(target.pos,bears,fighters)
# 5.0 expansion: camera, maps, tactical AI, training, persistent lobby.

# ===== src/modes/storm.py =====
MODES += ['듀오 쇼다운','연습장','1대1',*NEW_MODES]; TILE=30; display_surface=screen; world_surface=NativeSurface134((WIDTH,HEIGHT))
result_overlay=NativeSurface134((WIDTH,HEIGHT),pygame.SRCALPHA)
result_overlay.fill((0,0,0,165))
@lru_cache(maxsize=4)
def storm_view_buffer(size):return NativeSurface134(size,pygame.SRCALPHA)

def draw_storm_view(view,rings):
    fog=storm_view_buffer(view.size);fog.fill((0,0,0,0));pad=rings*TILE
    safe=ARENA.inflate(-2*pad,-2*pad)
    # Clip to arena first, then paint four disjoint strips in camera coordinates.
    area=ARENA.clip(view)
    if area.w<=0 or area.h<=0:return
    inner=safe.clip(area) if safe.w>0 and safe.h>0 else pygame.Rect(0,0,0,0)
    if inner.w<=0 or inner.h<=0:rects=[area]
    else:rects=[pygame.Rect(area.left,area.top,area.w,inner.top-area.top),pygame.Rect(area.left,inner.bottom,area.w,area.bottom-inner.bottom),pygame.Rect(area.left,inner.top,inner.left-area.left,inner.h),pygame.Rect(inner.right,inner.top,area.right-inner.right,inner.h)]
    for r in rects:
        if r.w and r.h:draw134.rect(fog,(157,208,53,110),r.move(-view.x,-view.y))
    screen.blit(fog,view.topleft)

def storm_rings73(mode,seconds):
    cap=min(ARENA.w//TILE,ARENA.h//TILE)//2
    if mode in ROUND_MODES:
        return min(cap,1+int((seconds-45+1e-7)/3)) if seconds>=45-1e-7 else 0
    return min(cap,1+int((seconds-SHOWDOWN_STORM_START+1e-7)/SHOWDOWN_STORM_STEP)) if seconds>=SHOWDOWN_STORM_START-1e-7 else 0
def storm_contains73(pos,rings=None):
    n=storm_state['rings'] if rings is None else rings
    if not n:return False
    pad=n*TILE
    return not (ARENA.left+pad<=pos.x<ARENA.right-pad and ARENA.top+pad<=pos.y<ARENA.bottom-pad)
def reset_storm_damage126(actor):
    actor._storm_ticks126=0;actor._storm_fraction126=0.

def tick_storm_damage126(actors,dt):
    # Ten ticks per tier. First damage at 0.2s, tenth at 2.0s;
    # tier two starts with the next 0.2s interval.
    for actor in actors:
        if not actor.alive or not storm_contains73(actor.pos):
            reset_storm_damage126(actor);continue
        if not isinstance(actor,Fighter) and not is_shadow(actor):continue
        actor._storm_fraction126=getattr(actor,'_storm_fraction126',0.)+dt
        while actor.alive and actor._storm_fraction126>=.2-1e-9:
            actor._storm_fraction126=max(0.,actor._storm_fraction126-.2)
            ticks=getattr(actor,'_storm_ticks126',0)
            actor._storm_ticks126=ticks+1
            dot_hurt127(actor,100*(1+ticks//10))
        if not actor.alive:reset_storm_damage126(actor)

def storm_escape73(bot,obstacles):
    n=storm_state['rings']
    if not n or not storm_contains73(bot.pos,n):return None
    pad=n*TILE;w=ARENA.w-2*pad;h=ARENA.h-2*pad
    if min(w,h)<=0:return None
    # Aim well inside the safe zone; hugging its edge caused repeated poison ticks.
    margin=min(80.,min(w,h)/2-1.)
    l,t,r,b=ARENA.left+pad+margin,ARENA.top+pad+margin,ARENA.right-pad-margin,ARENA.bottom-pad-margin
    q=pygame.Vector2(clamp(bot.pos.x,l,r),clamp(bot.pos.y,t,b))
    if q.distance_squared_to(bot.pos)<1:return None
    if valid_position(q,movement_radius(bot),obstacles):return q
    # Cache blocked-edge searches briefly so bots do not scan the grid at 120Hz.
    cached=getattr(bot,'_storm_goal73',None)
    if cached is not None and cached[0]==n and cached[1] is obstacles and _tick68<cached[2]:
        goal=cached[3]
        if goal is None or valid_position(goal,movement_radius(bot),obstacles):return goal
    pts=(pygame.Vector2(x,y) for x in range(ARENA.left+pad+15,ARENA.right-pad,30) for y in range(ARENA.top+pad+15,ARENA.bottom-pad,30))
    goal=min((p for p in pts if valid_position(p,movement_radius(bot),obstacles)),key=lambda p:p.distance_squared_to(bot.pos),default=None)
    bot._storm_goal73=(n,obstacles,_tick68+24,goal)
    return goal
@lru_cache(maxsize=2)
@cache_render_asset134
def spectator_tint73(size):
    surface=pygame.Surface(size,pygame.SRCALPHA);surface.fill((255,65,75,38));return surface

# ===== src/core/world_state.py =====
camera_rect=pygame.Rect(0,0,WIDTH,HEIGHT)
# HUD never overlaps the world. Both view sizes preserve the original 10:7 aspect.
HUD_VIEW=pygame.Rect(60,42,880,616)
FULL_VIEW=pygame.Rect(0,0,WIDTH,HEIGHT)
battle_hud_hidden=False
battle_view_surface=None
active_mode=''; active_objectives=[]; active_fighters=[]; active_bears=[]; active_ball=None; active_gems=[]; active_cubes=[]
shake_until=0; blue_star_team=None; blue_star_holder=None; map_choice='랜덤'; custom_map=[]; custom_map_saved=False; camera_enabled=True
MAP_FILE=PROFILE.with_name('arena_brawlers_map.json')
try:
    raw=ProfileStore.read(MAP_FILE, list)
    if not isinstance(raw,list): raise ValueError('Invalid map')
    custom_map=[(int(x),int(y),k) for x,y,k in raw if 1<=int(x)<=29 and 1<=int(y)<=18 and k in ('wall','bush','water','steel','spawn_blue','spawn_red')]
    custom_map_saved=True;map_choice='사용자 맵'
except (OSError,ValueError,TypeError): pass
profile.setdefault('trophies',0);profile.setdefault('coins',0);profile.setdefault('points',0);profile.setdefault('brawlers',{})
profile.setdefault('legacy_trophies',profile['trophies'] if not profile['brawlers'] else 0)
if '볼트' in profile['brawlers']:
    profile['brawlers'].setdefault('스파크',profile['brawlers'].pop('볼트'))
profile['brawlers']={n:data for n,data in profile['brawlers'].items() if n in NAMES}
for n in NAMES:
    profile['brawlers'].setdefault(n,{'level':11,'trophies':0,'skin':0})
    for k,v in [('trophies',0),('skin',0)]:profile['brawlers'][n].setdefault(k,v)
    profile['brawlers'][n]['level']=11

# ===== src/graphics/camera_view.py =====
def battle_view():
    base=FULL_VIEW if battle_hud_hidden else HUD_VIEW
    scale=min(base.w/max(1,camera_rect.w),base.h/max(1,camera_rect.h))
    w,h=max(1,round(camera_rect.w*scale)),max(1,round(camera_rect.h*scale))
    return pygame.Rect(base.centerx-w//2,base.centery-h//2,w,h)
def world_mouse(p):
    x,y=logical_mouse(p);v=battle_view()
    return pygame.Vector2(camera_rect.x+(x-v.x)*camera_rect.w/v.w,camera_rect.y+(y-v.y)*camera_rect.h/v.h)
def goal_replay_frame131(source):
    # Retain the independent goal replay at logical resolution to bound memory.
    w,h=source.get_size();ratio=min(1.,1000/max(1,w),700/max(1,h))
    raw=source.raw if isinstance(source,NativeSurface134) else source
    return pygame.transform.smoothscale(raw,(max(1,round(w*ratio)),max(1,round(h*ratio))))
def render_battle_view(source):
    global battle_view_surface
    v=battle_view();screen.fill((24,32,49));size=tuple(n*RASTER134 for n in v.size)
    raw=source.raw if isinstance(source,NativeSurface134) else source
    if raw.get_size()==size:screen.raw.blit(raw,point134(v.topleft));return
    if battle_view_surface is None or battle_view_surface.get_size()!=size:battle_view_surface=pygame.Surface(size,0,screen.raw)
    pygame.transform.smoothscale(raw,size,battle_view_surface)
    screen.raw.blit(battle_view_surface,point134(v.topleft))

# ===== src/modes/map_editor.py =====
def cell_rect(x,y):return pygame.Rect(ARENA.x+x*TILE,ARENA.y+y*TILE,TILE,TILE)
def map_cells(mode,variant):
    if variant in MAP_PACK120 and mode!='연습장':
        return new_map120(mode,variant)
    if mode in SHOWDOWN_MODES:
        if variant=='사용자 맵' and custom_map_saved:
            return [(x+14,y+20,k) for x,y,k in custom_map]
        cells=special_cells(mode)
        if variant=='랜덤':
            rng=random.Random(random.randrange(2**30));dx,dy=rng.choice((-3,0,3)),rng.choice((-3,0,3))
            cells=[(x+dx,y+dy,k) for x,y,k in cells]
        return cells
    if mode in MAP_SIZES:return special_cells(mode)
    if variant=='사용자 맵' and custom_map_saved:return list(custom_map)
    if mode=='1대1':
        # Fixed, horizontally mirrored cover; open spawn and middle lanes.
        half=[(8,5,'wall'),(9,5,'wall'),(8,6,'wall'),(9,6,'wall'),(11,12,'steel'),(12,12,'steel'),(5,8,'bush'),(5,9,'bush'),(6,8,'bush'),(6,9,'bush'),(10,15,'bush'),(11,15,'bush'),(10,16,'bush'),(11,16,'bush')]
        return half+[(30-x,y,k) for x,y,k in half]+[(15,7,'wall'),(15,12,'wall')]
    rng=random.Random(random.randrange(2**30) if variant=='랜덤' else 123+(sum(map(ord,mode)))); cells={}
    def block(x,y,w,h,k):
        for i in range(x,x+w):
            for j in range(y,y+h):
                if 2<=i<=28 and 1<=j<=18:cells[i,j]=k
    if mode=='연습장':
        block(12,3,2,2,'wall');block(17,14,2,2,'steel');return [(x,y,k) for (x,y),k in cells.items()]
    pattern=rng.randrange(3) if variant=='랜덤' else 0
    for x,y in [(5,3),(22,3),(5,15),(22,15),(10,6),(19,12)]:
        block(x,y,3 if pattern!=1 else 2,1 if pattern!=2 else 2,'wall')
    for x,y in [(3,7),(25,7),(11,2),(17,16),(12,12),(18,5)]:block(x,y,3,2,'bush')
    block(13,3,2,1,'steel');block(16,16,2,1,'steel')
    if mode not in ('브롤 볼','연습장'):
        block(7,9,2,2,'water');block(22,9,2,2,'water')
    if mode in ('쇼다운','듀오 쇼다운','녹아웃'):block(14,8,2,1,'wall');block(15,11,2,1,'wall')
    if mode=='하이스트':block(4,5,1,3,'wall');block(26,12,1,3,'wall')
    if mode=='젬 그랩':block(12,8,1,2,'bush');block(18,10,1,2,'bush')
    if mode=='핫존':block(8,4,2,1,'steel');block(21,15,2,1,'steel')
    if variant=='랜덤' and mode!='연습장':
        if pattern==1:
            block(11,9,1,2,'wall');block(19,9,1,2,'wall')
        elif pattern==2:
            block(9,4,2,2,'bush');block(21,15,2,2,'bush')
    # Keep spawn lanes and central objectives open.
    return [(x,y,k) for (x,y),k in cells.items()]
def duel_spawn(team,radius,obstacles,fighters,ignore=None):
    desired=pygame.Vector2(220 if team==0 else 780,365)
    if map_choice=='사용자 맵' and custom_map_saved:
        marker='spawn_blue' if team==0 else 'spawn_red'
        for x,y,k in custom_map:
            if k==marker:desired=pygame.Vector2(cell_rect(x,y).center);break
    result=find_free_position(desired,radius,obstacles,fighters,ignore,180)
    return result if result is not None else desired
def create_map(mode='브롤 볼'):
    obs=[]
    for x,y,k in map_cells(mode,map_choice):
        if k in ('spawn_blue','spawn_red'):continue
        o=Obstacle(cell_rect(x,y),k=='bush');o.kind=k;obs.append(o)
    return obs
def map_editor():
    global custom_map,map_choice,custom_map_saved
    message=''
    cells={(x,y):k for x,y,k in custom_map};k='wall';keys={pygame.K_1:'wall',pygame.K_2:'bush',pygame.K_3:'water',pygame.K_4:'steel',pygame.K_5:'spawn_blue',pygame.K_6:'spawn_red'}
    while True:
        clock.tick(60);screen.blit(field_surface,(0,0));smooth_draw132.rect(screen,(20,44,97),(0,0,WIDTH,65))
        ui_label('맵 제작기',16,8,WHITE,FONT,False);ui_label('좌클릭 배치 / 우클릭 삭제',16,37,WHITE,SMALL,False)
        for j,(kind,lab) in enumerate((('wall','1 벽'),('bush','2 풀'),('water','3 물'),('steel','4 강철'))):
            r=ui_card((255+j*105,5,98,53),(48,94,155),k==kind);screen.blit(tile_sprite(kind,22,22),(r.x+3,r.y+4));ui_label(lab,r.x+65,r.centery,WHITE,SMALL,width=55)
        ui_label('5 블루 시작 / 6 레드 시작',846,18,UI_GOLD,SMALL);ui_label('S 저장 · C 초기화 · ESC',846,43,WHITE,SMALL)
        if k.startswith('spawn_'):ui_label('1대1 '+('블루' if k=='spawn_blue' else '레드')+' 시작 위치 배치 중',500,HEIGHT-16,YELLOW,SMALL)
        if message:draw_text(message,500,HEIGHT-16,YELLOW,SMALL,True)
        for (x,y),kind in cells.items():
            if kind.startswith('spawn_'):
                r=cell_rect(x,y);c=BLUE if kind=='spawn_blue' else RED
                smooth_draw132.circle(screen,c,r.center,13);smooth_draw132.circle(screen,WHITE,r.center,13,2)
                ui_text('B' if kind=='spawn_blue' else 'R',r.centerx,r.centery,WHITE,SMALL,True)
            else:
                o=Obstacle(cell_rect(x,y),kind=='bush');o.kind=kind;o.draw()
        for e in pygame.event.get():
            if e.type==pygame.QUIT:pygame.quit();sys.exit()
            if e.type==pygame.KEYDOWN:
                if e.key==pygame.K_F11:toggle_fullscreen();continue
                if e.key==pygame.K_ESCAPE:return
                if e.key in keys:k=keys[e.key]
                if e.key==pygame.K_c:cells.clear()
                if e.key==pygame.K_s:
                    candidate=[(x,y,v) for (x,y),v in cells.items()]
                    preview=ObstacleList([Obstacle(cell_rect(x,y),v=='bush') for x,y,v in candidate if not v.startswith('spawn_')])
                    markers=[pygame.Vector2(cell_rect(x,y).center) for x,y,v in candidate if v.startswith('spawn_')]
                    if any(not valid_position(q,ACTOR_MOVE_RADIUS,preview) for q in markers) or (len(markers)==2 and markers[0].distance_squared_to(markers[1])<39**2):
                        message='시작 위치가 벽에 너무 가깝거나 서로 겹칩니다.';continue
                    # Check that enough walkable positions remain for a full match.
                    free=[]
                    for x in range(ARENA.left+35,ARENA.right-30,45):
                        for y in range(ARENA.top+35,ARENA.bottom-30,45):
                            if valid_position(pygame.Vector2(x,y),ACTOR_MOVE_RADIUS,preview):free.append((x,y))
                    if len(free)<10:
                        message='이동할 빈 공간이 부족합니다. 벽이나 물을 조금 지워주세요.';continue
                    try:ProfileStore.write(MAP_FILE, candidate)
                    except OSError:
                        message='맵 저장 실패: 파일 쓰기 권한을 확인하세요.';continue
                    custom_map=candidate;custom_map_saved=True;map_choice='사용자 맵'
                    return
        mx,my=logical_mouse(pygame.mouse.get_pos());x=int((mx-ARENA.x)//TILE);y=int((my-ARENA.y)//TILE)
        buttons=pygame.mouse.get_pressed()
        if 1<=x<=29 and 1<=y<=18:
            if buttons[0]:
                if k.startswith('spawn_'):
                    for key in [key for key,value in cells.items() if value==k]:cells.pop(key)
                cells[x,y]=k
            if buttons[2]:cells.pop((x,y),None)
        present()

# ===== src/combat/objective_contacts.py =====
def segment_dist(p,a,b):
    p,a,b=map(pygame.Vector2,(p,a,b));d=b-a
    return (p-a-d*clamp((p-a).dot(d)/d.length_squared(),0,1)).length() if d.length_squared() else distance(p,a)
def melee_objectives(f,a,b,r,damage,seen=None,devices=True):
    if devices:damage_devices_segment(f,a,b,r,damage,seen)
    for o in active_objectives:
        if o.get('hp',0)<=0 or o.get('team')==f.team:continue
        key=('objective',id(o))
        if seen is not None and key in seen:continue
        if objective_entry(a,b,o,r) is not None and not any(not w.bush and w.kind!='water' and w.rect.clipline(a,o['pos']) for w in current_obstacles):
            if seen is not None:seen.add(key)
            damage_objective(o,damage*attack_scale(f))
            if o['hp']<=0 and o['team']==-1:active_cubes.append(PowerCube(o['pos']));debris(o['pos'])
def projectile_contacts(shot,a,b,targets,objs,limit=1.,wall_contact=False):
    hits=[];seen=getattr(shot,'hit_targets',());l,r=min(a.x,b.x),max(a.x,b.x);top,bottom=min(a.y,b.y),max(a.y,b.y)
    for target in targets:
        if not target.alive or target.team==shot.team or target in seen:continue
        reach=shot.radius+target.radius
        if not (l-reach<=target.pos.x<=r+reach and top-reach<=target.pos.y<=bottom+reach):continue
        t=segment_circle_entry(a,b,target.pos.x,target.pos.y,reach)
        if t is not None and (t<limit if wall_contact else t<=limit):hits.append((t,0,target))
    for o in objs:
        if o.get('hp',0)<=0 or o.get('team')==shot.team or id(o) in getattr(shot,'objective_hits',()):continue
        t=objective_entry(a,b,o,shot.radius)
        if t is not None and (t<limit if wall_contact else t<=limit):hits.append((t,1,o))
    for d in enemy_devices(shot.team):
        if d in seen:continue
        reach=shot.radius+d.radius
        if not (l-reach<=d.pos.x<=r+reach and top-reach<=d.pos.y<=bottom+reach):continue
        t=device_entry127(a,b,d,shot.radius)
        if t is not None and (t<limit if wall_contact else t<=limit):hits.append((t,2,d))
    if not getattr(shot,'pierce',False):return [min(hits,key=lambda h:(h[0],h[1]))] if hits else []
    hits.sort(key=lambda h:(h[0],h[1]));return hits

def projectile_objective_damage(shot,o,cubes,point):
    if o.get('hp',0)<=0 or o.get('team')==shot.team:return
    if not hasattr(shot,'objective_hits'):shot.objective_hits=set()
    if id(o) in shot.objective_hits:return
    shot.objective_hits.add(id(o));damage_objective(o,shot.damage*attack_scale(shot.owner))
    if getattr(shot,'fire_group',None) is not None and is_enemy_safe(shot.owner,o):shot.fire_group.add(point)
    if o['hp']==0 and o['team']==-1:cubes.append(PowerCube(o['pos']));debris(o['pos'])

def hit_objective(shot,objs,cubes,dt):
    if not objs or not hasattr(shot,'vel'):return False
    a=shot.pos;b=a+shot.vel*min(dt,max(0,shot.life));hits=[]
    for o in objs:
        if o.get('hp',0)<=0 or o.get('team')==shot.team or id(o) in getattr(shot,'objective_hits',()):continue
        t=objective_entry(a,b,o,shot.radius)
        if t is not None:hits.append((t,o))
    if not hits:return False
    wall_t,_=(None,None) if shot.owner.name=='모티스' else first_wall_hit(a,b,shot.radius,current_obstacles)
    for t,o in sorted(hits,key=lambda item:item[0]):
        if wall_t is not None and t>=wall_t:continue
        projectile_objective_damage(shot,o,cubes,a.lerp(b,t))
        if not shot.pierce:return True
    return False

# ===== src/ai/mode_combat.py =====
def search_for_enemy(bot,dt,obstacles):
    # Use a short memory of visible targets, then visit reachable open lanes.
    last=getattr(bot,'last_visible_enemy',None); timer=getattr(bot,'search_timer',0)-dt; bot.search_timer=timer
    goal=getattr(bot,'search_goal',None)
    if last is not None:
        if distance(bot.pos,last)>30 and timer>0:
            bot_move_toward(bot,last,dt,obstacles);return
        bot.last_visible_enemy=None;goal=None;timer=0
    if goal is not None and timer>0 and distance(bot.pos,goal)>28:
        bot_move_toward(bot,goal,dt,obstacles);return
    if timer>0 and goal is None:return
    candidates=[]
    if active_mode=='젬 그랩':candidates.append(pygame.Vector2(500,365))
    if active_mode=='핫존':candidates.extend(o['pos'] for o in active_objectives)
    if active_mode=='브롤 볼' and active_ball:candidates.append(active_ball.pos.copy())
    if active_mode in ('쇼다운','듀오 쇼다운'):
        candidates.extend(c.pos.copy() for c in active_cubes if c.alive)
    # Patrol the map, rather than camping the nearest bush.
    candidates.extend(pygame.Vector2(ARENA.left+ARENA.w*x,ARENA.top+ARENA.h*y) for x,y in ((.22,.25),(.5,.25),(.78,.25),(.22,.5),(.5,.5),(.78,.5),(.22,.75),(.5,.75),(.78,.75)))
    random.shuffle(candidates)
    for candidate in candidates:
        if distance(bot.pos,candidate)<85 or not valid_position(candidate,movement_radius(bot),obstacles):continue
        if any(o.bush and o.rect.collidepoint(candidate) for o in obstacles):continue
        path=find_bot_path(bot.pos,candidate,movement_radius(bot),obstacles)
        if path:
            bot.search_goal=pygame.Vector2(candidate);bot.search_timer=4.0
            bot.ai_path=path;bot.ai_goal=pygame.Vector2(candidate);bot.ai_path_timer=1.0
            bot_move_toward(bot,candidate,dt,obstacles);return
    bot.search_goal=None;bot.search_timer=.4
    # On heavily blocked user maps, try a short legal movement.
    for _ in range(8):
        v=pygame.Vector2(1,0).rotate(random.randrange(360))
        if distance(move_circle(bot.pos,v*30,movement_radius(bot),obstacles),bot.pos)>15:
            bot.search_goal=bot.pos+v*30;break
def ai_mode_combat(bot,fighters,bears,dt,obstacles,projectiles):
    if not bot.alive or bot.jump_timer or bot.stun_timer or getattr(bot,'mortis_left',0):return
    for m in current_mines:
        if m.team!=bot.team and hasattr(m,'trigger') and distance(m.pos,bot.pos)<m.explosion_radius+bot.radius+20:
            away=direction(m.pos,bot.pos);bot_move_toward(bot,bot.pos+away*110,dt,obstacles);return
    target=get_target(bot,fighters,bears); allies=[a for a in fighters if a.alive and a.team==bot.team and a is not bot]
    if active_mode=='젬 그랩' and target and allies and bot.gems<3:
        carrier=max(allies,key=lambda a:a.gems)
        if carrier.gems>=5 and distance(bot.pos,carrier.pos)>125 and distance(target.pos,carrier.pos)<220:bot_move_toward(bot,carrier.pos,dt,obstacles);return
    if active_mode=='젬 그랩' and bot.gems>=5 and target and distance(bot.pos,target.pos)<200:
        bot_move_toward(bot,bot.pos+direction(target.pos,bot.pos)*120,dt,obstacles);return
    if active_mode=='핫존' and active_objectives and bot.hp>bot.max_hp*.4:
        zone=min(active_objectives,key=lambda o:distance(bot.pos,o['pos'])+90*sum(distance(a.pos,o['pos'])<o['r'] for a in allies))
        if distance(bot.pos,zone['pos'])>zone['r'] and (not target or distance(bot.pos,target.pos)>bot.attack_range):bot_move_toward(bot,zone['pos'],dt,obstacles);return
    if active_mode=='듀오 쇼다운' and allies:
        partner=allies[0]
        if distance(bot.pos,partner.pos)>150 and (not target or distance(bot.pos,target.pos)>bot.attack_range):
            bot_move_toward(bot,partner.pos,dt,obstacles);return
    if not target:
        search_for_enemy(bot,dt,obstacles);return
    bot.last_visible_enemy=target.pos.copy();bot.search_timer=3.0;bot.search_goal=None
    d=distance(bot.pos,target.pos);aim=lead68(bot,target)
    clear=not wall_blocks(bot.pos,aim,obstacles)
    if bot.super_charge>=100 and bot.hp>bot.max_hp*.3:
        if bot.name=='보':bot.use_super(aim,projectiles,fighters,bears)
        elif bot.name=='엘 프리모' and d<270:
            enemies=[e for e in fighters if e.alive and e.team!=bot.team and distance(bot.pos,e.pos)<270]
            if enemies:bot.use_super(max(enemies,key=lambda e:sum(distance(e.pos,t.pos)<90 for t in enemies)).pos,projectiles,fighters,bears)
        elif bot.name=='모티스' and d<300:bot.use_super(aim,projectiles,fighters,bears)
        elif bot.name=='셸리' and d<130 and clear:bot.use_super(aim,projectiles,fighters,bears)
        elif bot.name=='니타' and d<230:bot.use_super(aim,projectiles,fighters,bears)
    if not clear and not getattr(bot,'retreating',False) and bot.hp>bot.max_hp*.3:
        bot_move_toward(bot,target.pos,dt,obstacles);return
    if clear and d<bot.attack_range and bot.hp>bot.max_hp*.3 and ammo_attack120(bot,target,obstacles) and random.random()<dt*(.85,5,40)[difficulty]:bot.attack(aim,projectiles,fighters,bears)
    ai_basic_combat(bot,fighters,bears,dt,obstacles,projectiles)
    if clear and bot.ammo and bot.name not in ('모티스','엘 프리모') and d<bot.attack_range and not getattr(bot,'retreating',False):
        side=direction(bot.pos,target.pos).rotate(90 if int(pygame.time.get_ticks()/700)%2 else -90);bot.move(side.x,side.y,dt*.35,obstacles)
# Battle HUD: logical screen coordinates, independent of world camera and fullscreen.

# ===== src/ui/battle_hud.py =====
@lru_cache(maxsize=768)
def outlined_text(font,text,color):
    image=cached_text(font,text,color)
    outline=cached_text(font,text,(23,20,35))
    result=pygame.Surface((image.get_width()+4,image.get_height()+4),pygame.SRCALPHA)
    for x,y in ((0,2),(4,2),(2,0),(2,4),(1,1),(3,1),(1,3),(3,3)):
        result.blit(outline,(x,y))
    result.blit(image,(2,2))
    physical=pygame.Surface(tuple(v*RASTER134 for v in result.get_size()),pygame.SRCALPHA)
    hi=native_image134(outline)
    for x,y in ((0,2),(4,2),(2,0),(2,4),(1,1),(3,1),(1,3),(3,3)):physical.blit(hi,point134((x,y)))
    physical.blit(native_image134(image),point134((2,2)))
    return register_native134(result,physical)
def ui_text(text,x,y,color=WHITE,font=FONT,center=False):
    img=outlined_text(font,str(text),tuple(color));pos=(round(x),round(y))
    screen.blit(img,img.get_rect(center=pos) if center else pos)
def draw_ammo_ui(x,y,f,w,h,gap):
    capacity=ammo_capacity(f)
    if capacity==1:w=3*w+2*gap
    for i in range(capacity):
        r=pygame.Rect(round(x+i*(w+gap)),round(y),w,h)
        smooth_draw132.rect(screen,(35,27,37),r,border_radius=min(4,h//2))
        ratio=1 if i<f.ammo else clamp(f.reload_timer/meg_reload(f),0,1) if i==f.ammo else 0
        n=round((w-2)*ratio)
        if n>0:smooth_draw132.rect(screen,(255,177,45) if i<f.ammo else (255,221,103),(r.x+1,r.y+1,n,max(1,h-2)),border_radius=2)
def hud_bar(rect,ratio,color):
    r=pygame.Rect(rect);smooth_draw132.rect(screen,(25,24,38),r,border_radius=5)
    n=round((r.w-4)*clamp(ratio,0,1))
    if n>0:
        smooth_draw132.rect(screen,color,(r.x+2,r.y+2,n,r.h-4),border_radius=3)
        if r.h>=10:smooth_draw132.rect(screen,tuple(min(255,c+30) for c in color),(r.x+3,r.y+2,max(1,n-2),2),border_radius=1)
def draw_battle_hud_base(p,fs,mode,score,objs,elapsed,auto_aim,overtime,round_number,respawns,spectator=None,message='',steps=0,shots=0,ending=None):
    # Dedicated 42px strips: no screen-space panels are drawn over the map.
    col=(24,37,76) if p.alive else (88,30,54)
    smooth_draw132.rect(screen,col,(0,0,WIDTH,42));smooth_draw132.rect(screen,col,(0,658,WIDTH,42))
    smooth_draw132.line(screen,(10,19,42),(0,41),(WIDTH,41),3)
    smooth_draw132.line(screen,(10,19,42),(0,658),(WIDTH,658),3)
    screen.set_clip((0,0,WIDTH,42))
    ui_text(mode,8,0,YELLOW,SMALL);ui_text('Q 조준 '+('ON' if auto_aim else 'OFF'),8,20,(135,245,155) if auto_aim else WHITE,SMALL)
    ui_text(f'FPS {clock.get_fps():.0f}',992-cached_text(SMALL,f'FPS {clock.get_fps():.0f}',WHITE).get_width(),0,WHITE,SMALL)
    ui_text('F2 HUD 숨기기',866,20,(180,210,240),SMALL)
    live=[f for f in fs if f.alive]
    if mode in ('쇼다운','듀오 쇼다운'):
        rank=storm_state['rank'];n=len({f.team for f in live}) if mode=='듀오 쇼다운' else len(live)
        title=f'{rank}위' if rank is not None else f'생존 {n}/{len({f.team for f in fs}) if mode=="듀오 쇼다운" else len(fs)}'
        detail=f'큐브 {p.cubes}'
    elif mode=='연습장':title='전투 연습장';detail='H 자원 충전'
    elif mode in PVE_MODES:title=format_time(elapsed);detail=mode
    elif mode=='빅 게임':title=format_time(max(0,120-elapsed));detail='거대 브롤러 생존전'
    else:
        if mode=='젬 그랩':values=[sum(f.gems for f in fs if f.team==t) for t in (0,1)]
        elif mode=='하이스트':values=[f"{sum(o['hp'] for o in objs if o.get('team')==t)/800:.0f}%" for t in (0,1)]
        elif mode=='핫존':values=[f'{int(v)}%' for v in score]
        else:values=[int(v) for v in score]
        sec=max(0,(150 if mode=="바스켓 브롤" else 240 if overtime else 180)-int(elapsed));title=f'{sec//60}:{sec%60:02d}' if mode not in ROUND_MODES else f'라운드 {round_number}/3'
        ui_card((338,2,90,32),(32,117,214),False,8);ui_card((572,2,90,32),(196,53,75),False,8)
        ui_text(values[0],383,18,WHITE,FONT,True);ui_text(values[1],617,18,WHITE,FONT,True)
        detail=f'보유 젬 {p.gems}' if mode=='젬 그랩' else ''
    if ending is None:
        ui_card((432,1,136,22),(18,27,49),False,6)
        ui_text(title,500,11,WHITE,SMALL,True);ui_label(message or detail,500,30,YELLOW,SMALL,width=270)
    else:
        seconds,label,color=ending
        ui_text(seconds,535,20,color,UI_TITLE,True)
        ui_text(label,454,20,WHITE,UI_SMALL,True)
    draw_life_roster(p,fs,mode,respawns,spectator)
    screen.set_clip((0,658,WIDTH,42))
    ui_text(f'HP {max(0,int(p.hp)):,}/{p.max_hp:,}',8,658,WHITE,SMALL)
    hud_bar((8,680,93,9),p.hp/p.max_hp,(87,211,75));draw_ammo_ui(108,679,p,25,11,3)
    if not p.alive:
        draw_spectator_panel(p,spectator,mode,fs,respawns)
    elif diagnostics:
        draw_perf68(shots,steps)
    elif mode=='연습장' or p.show_stats:
        seconds=max(1,(pygame.time.get_ticks()-p.stat_start)/1000)
        ui_text(f'피해 {int(p.stat_damage):,} · DPS {int(p.stat_damage/seconds):,}',207,658,YELLOW,SMALL)
        ui_text(f'처치 {p.stat_kills} · 사망 {p.stat_deaths}',207,678,WHITE,SMALL)
    else:draw_gear_hud(p)
    active=hyper_on(p);ratio=clamp(p.hyper_timer/hyper_duration(p) if active else p.hyper_charge/100,0,1)
    data=((1-p.gadget_cd/gadget_cooldown(p),(45,197,91),'E 가젯','메카 전용' if p.name=='메그' and not p.meg_mech else '준비' if p.gadget_cd<=0 else f'{math.ceil(p.gadget_cd)}초'),(p.super_charge/100,(242,185,40),('강철 팔뚝' if p.meg_mech else '거대 메카') if p.name=='메그' else '궁극기',('비활성' if not sirius_ready(p) else '준비') if p.super_charge>=100 else f'{int(p.super_charge)}%'),(ratio,(168,77,237),'R 하이퍼',f'{p.hyper_timer:.1f}초' if active else f'{int(p.hyper_charge)}%'))
    if p.alive:
        for i,(r,c,label,value) in enumerate(data):
            x=562+i*145;ui_text(label+' '+value,x,659,WHITE,SMALL);hud_bar((x,681,97 if i==1 and p.name=='체스터' else 133,9),r,c)
            if i==1 and p.name=='체스터':draw_chester_icon(p,x+102,663)
            if i==1 and p.name=='메그' and p.meg_mech:ui_put_icon('claw',x+124,667,16,YELLOW)
    else:ui_text('←→ 관전 · F7 '+('자동 ON' if getattr(p,'_spectator_auto120',False) else '자동 OFF'),740,678,WHITE,SMALL)
    screen.set_clip(None)
def select_spectator(player,fighters,current=None,step=0):
    if player.alive:return None
    living=[f for f in fighters if f.alive and f is not player]
    allies=[f for f in living if f.team==player.team]
    candidates=allies or living
    if not candidates:return None
    if current not in candidates:return candidates[0 if step>=0 else -1]
    return candidates[(candidates.index(current)+step)%len(candidates)]
@lru_cache(maxsize=32)
@cache_render_asset134
def life_portrait(name,alive):
    if name in BRAWLERS:img=lobby_sprite(name,30).copy()
    else:
        img=pygame.Surface((30,30),pygame.SRCALPHA)
        draw134.rect(img,(154,170,187),(5,5,20,20),border_radius=5)
        draw134.rect(img,(47,58,76),(8,10,14,8),border_radius=2)
    if not alive:img.fill((105,105,105,255),special_flags=pygame.BLEND_RGBA_MULT)
    return img
def draw_life_roster(player,fighters,mode,respawns,spectator):
    if mode=='듀오 쇼다운':groups=([f for f in fighters if f.team<2],[f for f in fighters if f.team>=2])
    elif mode=='쇼다운':groups=(fighters[:5],fighters[5:])
    else:groups=([f for f in fighters if f.team==player.team],[f for f in fighters if f.team!=player.team])
    for x,group in zip((150,670),groups):
        for i,f in enumerate(group[:5]):
            r=pygame.Rect(x+i*31,3,29,36);c=DUO_COLORS[f.team%5] if mode=='듀오 쇼다운' else BLUE if f.team==player.team else RED
            smooth_draw132.rect(screen,c,r,border_radius=4);screen.blit(life_portrait(f.name,f.alive),(r.x-1,4))
            if not f.alive:
                smooth_draw132.line(screen,RED,(r.x+6,10),(r.x+23,27),2);smooth_draw132.line(screen,RED,(r.x+23,10),(r.x+6,27),2)
                if f in respawns:ui_text(math.ceil(max(0,respawns[f])),r.centerx,31,WHITE,SMALL,True)
            if f is player or f is spectator:smooth_draw132.rect(screen,YELLOW if f is player else WHITE,r,2,border_radius=4)
def draw_spectator_panel(player,target,mode,fighters,respawns):
    name=target.name if target is not None else '대상 없음'
    status=f'핫도그 부활 {player.revive_status.pending:.1f}초' if revive_pending(player) else f'부활 {max(0,respawns[player]):.1f}초' if player in respawns else '다음 라운드 대기' if mode in ROUND_MODES else '탈락 · 관전' if mode in ('쇼다운','듀오 쇼다운') else '부활 대기'
    ui_text('관전: '+name,207,658,WHITE,SMALL);ui_text(status,207,678,(255,180,190),SMALL)

# ===== src/core/run_match.py =====
def run_game(mode,brawler,gadget_choice=0):
    global screen,camera_rect
    apply_visual_theme82(mode)
    try:
        return MatchContext(mode,brawler,gadget_choice).run()
    except ValueError as exc:
        if not str(exc).startswith(('듀오 쇼다운:','쇼다운:')):raise
        screen=display_surface;screen.fill((25,40,75))
        draw_text(str(exc),WIDTH//2,HEIGHT//2,YELLOW,FONT,True)
        draw_text('맵의 빈 공간을 늘려 주세요. ESC: 메뉴',WIDTH//2,HEIGHT//2+45,WHITE,FONT,True); present()
        while True:
            clock.tick(30)
            for event in pygame.event.get():
                if event.type==pygame.QUIT:pygame.quit();sys.exit()
                if event.type==pygame.KEYDOWN and event.key==pygame.K_F11:toggle_fullscreen();present()
                if event.type==pygame.KEYDOWN and event.key==pygame.K_ESCAPE:return
    finally:
        screen=display_surface;camera_rect=pygame.Rect(0,0,WIDTH,HEIGHT)
        release_match_references()

def release_match_references():
    global active_mode, active_ball
    global blue_star_team, blue_star_holder
    active_mode='';active_ball=None;blue_star_team=None;blue_star_holder=None
    for objects in (active_fighters,active_bears,active_objectives,active_gems,active_cubes,current_obstacles,
                    current_new_shots,current_mines,current_totems,current_effects,current_popups,fire_zones,ghosts,ghost_visuals):
        objects.clear()
    syrup_cache.clear()
    storm_state.update(rings=0,rank=None)
    configure_world("")

# ===== src/modes/training.py =====
class TrainingRobot(Fighter):
    def _robot_core_tick_target(self, dt):
        self.invulnerable_timer = max(0, self.invulnerable_timer - dt)
        self.stun_timer = max(0, self.stun_timer - dt)
        self.slow_timer = max(0, self.slow_timer - dt)
        if self.knockback_timer > 0:
            apply_knockback(self, dt, current_obstacles)
        else:
            self.velocity5.update(0, 0)
        if self.burn_timer > 0:
            self.burn_timer = max(0, self.burn_timer - dt)
            self.burn_tick_timer -= dt
            while self.burn_tick_timer <= 0 and self.alive:
                self.hurt(450, self.burn_source)
                self.burn_tick_timer += 1
                add_effect(self.pos, 24, (255, 105, 35), 0.3, 3)
    def _robot_core_reset_target(self):
        reset_spark_state(self)
        self.root_timer=0.
        self.pos.update(self.anchor)
        self.hp = self.max_hp
        self.alive = True
        self.knockback_timer = 0
        self.dash_timer = 0
        self.stun_timer = 0
        self.velocity5.update(0, 0)
        self.invulnerable_timer = 0
        self.burn_timer = 0
        self.slow_timer = 0
        self.flash_until = 0
    def draw(self):
        if not self.alive:
            return
        x, y = map(int, self.pos)
        flash = pygame.time.get_ticks() < getattr(self, 'flash_until', 0)
        metal = (245, 250, 255) if flash else (147, 164, 182)
        smooth_draw132.ellipse(screen, (32, 49, 50), (x - 22, y + 8, 44, 14))
        smooth_draw132.ellipse(screen, BLUE if self.team==0 else RED, (x - 20, y + 6, 40, 14), 2)
        if self.lift_timer > 0:
            h=lift_height(self);draw_lift_ring(self.pos,h);y-=round(h)
        for dx in (-13, 5):
            smooth_draw132.rect(screen, (46, 55, 71), (x + dx, y + 4, 9, 12), border_radius=3)
        smooth_draw132.rect(screen, (38, 45, 60), (x - 17, y - 18, 34, 29), border_radius=7)
        smooth_draw132.rect(screen, metal, (x - 14, y - 15, 28, 23), border_radius=5)
        smooth_draw132.rect(screen, (38, 45, 60), (x - 20, y - 40, 40, 27), border_radius=8)
        smooth_draw132.rect(screen, metal, (x - 17, y - 37, 34, 21), border_radius=6)
        smooth_draw132.rect(screen, (49, 59, 76), (x - 13, y - 32, 26, 11), border_radius=4)
        for dx in (-7, 7):
            smooth_draw132.circle(screen, (255, 100, 65), (x + dx, y - 27), 3)
        smooth_draw132.line(screen, (58, 69, 85), (x, y - 40), (x, y - 47), 3)
        smooth_draw132.circle(screen, (255, 196, 65), (x, y - 48), 4)
        for dx in (-23, 16):
            smooth_draw132.rect(screen, (91, 109, 129), (x + dx, y - 14, 7, 19), border_radius=3)
        draw_health_bar(x, y - 55, self.hp, self.max_hp,color=actor_health_color(self))
        draw_text(int(self.hp), x, y - 65, WHITE, SMALL, True)
        draw_text(self.name, x, y + 29, WHITE, SMALL, True)
        if self.revive_status.mark>0:draw_hotdog(self.pos+pygame.Vector2(0,-82),0,12)
        if self.revive_status.link_active(self):smooth_draw132.circle(screen,PURPLE,self.pos,self.radius+9,2)
    def _robot63(self, dt):
        if self.lift_timer > 0:
            tick_lift(self, dt)
            return
        self.root_timer = max(0.0, self.root_timer - dt)
        return self._robot_core_tick_target(dt)
    def __init__(self, x, y):
        super().__init__(x, y, 1, '니타')
        self.name = '훈련 로봇'
        self.max_hp = 100000
        self.hp = self.max_hp
        self.anchor = self.pos.copy()
        self.color = (150, 170, 190)
        self.speed = 0
        self.radius = 17
        self.star = -1
        self.invulnerable_timer = 0
        set_gears(self, ())
    def reset_target(self):
        self._robot_core_reset_target()
        clear_candy_status(self);reset_new_state(self)
    def tick_target(self, dt):
        self._robot63(dt)
        tick_gear_reveal(self, dt)
class TrainingShot:
    def __init__(self,owner,target):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy()
        self.vel=direction(owner.pos,target)*450.;self.life=2.;self.radius=6.;self.damage=2000.;self.pierce=False;self.color=(255,177,78)
    def update(self,dt,obstacles,fighters,bears):
        step=min(dt,self.life);self.life-=step;a=self.pos.copy();b=a+self.vel*step
        wall,_=first_wall_hit(a,b,self.radius,obstacles)
        candidates=[]
        for f in (*fighters,*bears,*enemy_devices(self.team)):
            if not f.alive or f.team==self.team:continue
            if getattr(f,'invulnerable_timer',0)>0 or is_floating(f) or getattr(f,'jump_timer',0)>0 or getattr(f,'lift_timer',0)>0:continue
            hit=device_entry127(a,b,f,self.radius)
            if hit is not None and (wall is None or hit<wall):
                # A player overlapping the stationary target intercepts the shot on a tie.
                candidates.append((hit,not getattr(f,'human',False),f))
        if candidates:
            hit,_,f=min(candidates,key=lambda x:x[:2]);self.pos=a.lerp(b,hit);f.hurt(self.damage,self.owner)
            add_effect(self.pos,18,self.color,.18,2);return False
        self.pos=b if wall is None else a.lerp(b,wall)
        return wall is None and self.life>1e-8 and ARENA.collidepoint(self.pos)
    def draw(self):
        smooth_draw132.line(screen,self.color,self.pos-self.vel.normalize()*18,self.pos,5)
        smooth_draw132.circle(screen,(255,244,192),self.pos,5)

class SupportTrainingRobot(TrainingRobot):
    def __init__(self,x,y,shooter=False):
        super().__init__(x,y);self.shooter=shooter;self.team=1 if shooter else 0
        self.name='사격 봇' if shooter else '아군 봇';self.max_hp=100000 if shooter else 10000;self.hp=self.max_hp
        self.fire_timer=2.;self.training_target=None
    def reset_target(self):
        super().reset_target();self.revive_status.clear();self.fire_timer=2.
    def tick_target(self,dt):
        super().tick_target(dt)
        if not self.alive:return
        self.pos.update(self.anchor);self.knockback_timer=0.
        if not self.shooter or fear_active(self) or self.stun_timer>0 or self.lift_timer>0 or is_floating(self):return
        self.fire_timer-=dt
        if self.fire_timer<=1e-9:
            self.fire_timer+=2.
            if self.training_target is not None and self.training_target.alive:
                current_new_shots.append(TrainingShot(self,self.training_target.pos))
                add_effect(self.pos,22,(255,184,74),.18,2)
    def draw(self):
        super().draw()
        if not self.alive:return
        x,y=self.pos;c=RED if self.shooter else BLUE
        smooth_draw132.ellipse(screen,c,(x-22,y+5,44,15),3)
        if self.shooter:
            smooth_draw132.line(screen,(39,40,50),(x+4,y-10),(x+30,y-10),11)
            smooth_draw132.line(screen,(165,184,202),(x+4,y-10),(x+30,y-10),6)
            draw_text(f'{max(0,self.fire_timer):.1f}초',x,y+44,WHITE,SMALL,True)

def add_support_training_pair(fighters,obstacles):
    a=pygame.Vector2(135,350);b=pygame.Vector2(375,350)
    # Training lane must have a clear shot even on a custom map.
    obstacles[:]=[o for o in obstacles if o.bush or not o.rect.inflate(52,52).clipline(a,b)]
    for f in fighters[1:]:
        if segment_dist(f.pos,a,b)<45:
            q=find_free_position(f.pos+pygame.Vector2(0,85),movement_radius(f),obstacles,fighters,f)
            if q is not None:f.pos=q
    shooter=SupportTrainingRobot(a.x,a.y,True);ally=SupportTrainingRobot(b.x,b.y)
    shooter.training_target=ally;fighters.extend((shooter,ally))

# ===== src/modes/showdown.py =====
DUO_COLORS=(BLUE,(245,87,87),(250,196,55),(186,116,255),(76,222,139)); DUO_RESPAWN_SECONDS=15.0
def showdown_spawn(team,count,member=0,duo=False):
    # Equidistant positions along a rectangular inset perimeter; pair shares a lane.
    inset=75.; w=ARENA.w-2*inset;h=ARENA.h-2*inset
    t=(2*(w+h)*team/max(1,count)+w*.5)%(2*(w+h))
    if t<w:x,y,dx,dy=t,0,1,0
    elif t<w+h:x,y,dx,dy=w,t-w,0,1
    elif t<2*w+h:x,y,dx,dy=2*w+h-t,h,-1,0
    else:x,y,dx,dy=0,2*(w+h)-t,0,-1
    shift=(member*2-1)*28 if duo else 0
    return pygame.Vector2(ARENA.left+inset+clamp(x+dx*shift,0,w),ARENA.top+inset+clamp(y+dy*shift,0,h))

def create_showdown_fighters(mode,brawler,gadget_choice,obstacles):
    fighters=[];duo=mode=='듀오 쇼다운';count=1+opponent_count71(mode)
    for team in range(count):
        used=set()
        for member in range(2 if duo else 1):
            human=team==0 and member==0
            name=brawler if human else team_bot_name('ally',0,used,1) if team==0 else random_bot_name('enemy',used)
            if name is None:continue
            used.add(name);desired=showdown_spawn(team,count,member,duo)
            pos=find_free_position(desired,ACTOR_MOVE_RADIUS,obstacles,fighters,None,120)
            if pos is None:raise ValueError(f'{mode}: 가장자리 생성 공간이 부족합니다.')
            f=create_fighter(pos.x,pos.y,team,name,human);f.gadget_choice=gadget_choice if human else random.randrange(2);fighters.append(f)
    return fighters,fighters[0]

def create_duo_fighters(brawler,gadget_choice,obstacles):
    return create_showdown_fighters('듀오 쇼다운',brawler,gadget_choice,obstacles)
def update_duo_respawns(fighters,timers,dt,obstacles):
    # A fully eliminated team never respawns, even if a timer was about to finish.
    living={};pending=set()
    for f in fighters:
        if f.alive:living.setdefault(f.team,[]).append(f)
        elif revive_pending(f):pending.add(f.team)
    for f in fighters:
        if f.alive or revive_pending(f):
            timers.pop(f,None);continue
        if not living.get(f.team):
            if f.team not in pending:timers.pop(f,None)
            continue
        if f not in timers:
            timers[f]=DUO_RESPAWN_SECONDS
            continue
        timers[f]=max(0,timers[f]-dt)
        if timers[f]>0:continue
        partner=living[f.team][0]; pos=find_free_position(partner.pos,movement_radius(f),obstacles,fighters,f,150)
        if pos is None:continue
        preserve={k:getattr(f,k) for k in ('gadget_choice','star','super_charge','hyper_charge','gadget_cd','stat_damage','stat_heal','stat_kills','stat_deaths','stat_start','show_stats','gears','hyper_cycle')}
        if hasattr(f,'ai_loadout'):preserve['ai_loadout']=f.ai_loadout
        fresh=create_fighter(pos.x,pos.y,f.team,f.name,f.human)
        f.__dict__.clear();f.__dict__.update(fresh.__dict__);f.__dict__.update(preserve);reset_gear_state(f)
        if f.name=='서지' and f.star==1:f.super_charge=100.
        f.rebuild_timer=REBUILD_TIME;f.invulnerable_timer=REBUILD_TIME+RESPAWN_PROTECTION;f.respawn_protection=f.invulnerable_timer; timers.pop(f,None)

# ===== src/combat/knockback.py =====
def apply_knockback(f,dt,obstacles):
    if getattr(f,"respawn_protection",0)>0:f.knockback_timer=0.;return
    drop_knocked_ball(f)
    # Apply exactly one knockback step per frame without AI steering or anchor snap-back.
    if is_floating(f):f.knockback_timer=0.;return
    if not f.alive or f.jump_timer>0 or getattr(f,"lift_timer",0)>0:return
    f.dash_timer=0;f.dash_damage=0
    if getattr(f,'mortis_left',0)>0 and not getattr(f,'mortis_bat',False):f.mortis_left=0
    step=min(dt,f.knockback_timer); old=f.pos.copy()
    f.pos=move_circle(f.pos,f.knockback_vector*f.knockback_speed*step*knockback_scale(f),movement_radius(f),obstacles)
    if getattr(f,'_damian_stun_wall127',False):
        if old.distance_squared_to(f.pos)<(f.knockback_speed*step*knockback_scale(f))**2*.75:
            f.stun_timer=max(getattr(f,'stun_timer',0),.5);f._damian_stun_wall127=False;f.knockback_timer=0.
        elif f.knockback_timer<=step+1e-8:f._damian_stun_wall127=False
    f.knockback_timer=max(0,f.knockback_timer-step); f.velocity5=(f.pos-old)/max(.001,dt)
# 5.0 presentation update: pure rules and cached original creature graphics.
def gem_leader(totals):
    if totals[0]>=10 and totals[0]>totals[1]:return 0
    if totals[1]>=10 and totals[1]>totals[0]:return 1
    return None
def clear_round_protection(f):
    reset_storm_damage126(f);f._shield_source126=None
    f.rebuild_timer=0.;f.revive_status.clear();f.doug_buff=0
    clear_candy_status(f);reset_chester(f,False)
    reset_new_state(f)
    f.piper_homing=False;f.piper_jump_boost=False
    f.hyper_timer=0;f.extra_shield=0;f.extra_shield_time=0;f.ghost_path=None;reset_poco_status(f);f.band_speed=0;f.nita_reload=0;f.long_dash=False;f.rush=0;f.deflect=0
    f.invulnerable_timer=f.respawn_protection=0.0; f.shield_timer=0; f.dash_timer=0; f.dash_damage=0
    if f.name=='모티스':
        f.mortis_bat=False; f.mortis_left=0; f.mortis_hits.clear()
    if f.name=='시리우스':f.shadow_controller.clear();f.shadow_inventory.clear()

# ===== src/graphics/summons.py =====
@lru_cache(maxsize=128)
@cache_render_asset134
def bear_sprite(frame,flash,attack=0,heading=0,paw=1):
    surf=pygame.Surface((68,68),pygame.SRCALPHA); ink=(57,34,34); fur=(172,49,48); light=(222,79,59); muzzle=(239,183,113)
    def oval(r,c,w=2):
        draw134.ellipse(surf,c,r);draw134.ellipse(surf,ink,r,w)
    oval((11,45+frame*2,20,19),fur);oval((37,47-frame*2,20,17),fur)
    oval((10,24,48,35),fur);oval((22,31,26,25),light)
    if not attack or paw>0: oval((2,29,19,25),fur)
    if not attack or paw<0: oval((47,29,19,25),fur)
    if attack:
        d=pygame.Vector2(1,0).rotate(heading*45); side=pygame.Vector2(-d.y,d.x); shoulder=pygame.Vector2(34+12*paw,39)
        tip=pygame.Vector2(34,37)+d*(26,24,17)[attack-1]+side*paw*(-6,5,9)[attack-1]; draw134.line(surf,ink,shoulder,tip,18)
        draw134.line(surf,fur,shoulder,tip,14); oval((round(tip.x)-9,round(tip.y)-9,18,18),light)
        for i in (-1,0,1):
            a=tip+side*i*4+d*3;b=a+d*5
            draw134.line(surf,muzzle,a,b,2)
    oval((8,3,19,19),fur);oval((41,3,19,19),fur)
    oval((13,8,9,9),light,1);oval((46,8,9,9),light,1)
    oval((12,9,44,37),light);oval((22,25,24,17),muzzle)
    draw134.polygon(surf,ink,[(27,27),(41,27),(34,34)]); draw134.arc(surf,ink,(26,30,16,10),3.14,6.28,2)
    for x in (23,44):
        draw134.ellipse(surf,ink,(x-3,18,7,8));draw134.circle(surf,(255,244,211),(x,20),1)
    for x in ((8,53) if not attack else ((8,) if paw>0 else (53,))):
        for i in range(3):draw134.line(surf,muzzle,(x+i*3,45),(x+i*3,49),2)
    if flash:surf.fill((75,75,75,0),special_flags=pygame.BLEND_RGBA_ADD)
    return surf
@lru_cache(maxsize=32)
def bear_swipe_effect(heading,paw,phase):
    surf=pygame.Surface((128,128),pygame.SRCALPHA); d=pygame.Vector2(1,0).rotate(heading*45); side=pygame.Vector2(-d.y,d.x)
    origin=pygame.Vector2(64,64)
    for i in (-1,0,1):
        center=origin+d*(34+5*i)+side*i*7; pts=[center+d*(12*(1-t*t))+side*(t*16+paw*(phase*5-3)) for t in (-1,-.67,-.33,0,.33,.67,1)]
        draw134.lines(surf,(132,71,37,145),False,pts,5); draw134.lines(surf,(255,226,158,235 if phase==0 else 160),False,pts,2)
    return surf
@lru_cache(maxsize=6)
@cache_render_asset134
def bat_sprite(frame,facing):
    surf=pygame.Surface((64,64),pygame.SRCALPHA); ink=(38,22,53);wing=(105,54,158);membrane=(166,99,202)
    tip=(12,23,38)[frame]
    for side in (-1,1):
        points=[(32,34),(32+side*14,tip-4),(32+side*30,tip),(32+side*25,41),(32+side*17,35),(32+side*11,47),(32,42)]
        draw134.polygon(surf,wing,points);draw134.polygon(surf,ink,points,2)
        draw134.line(surf,membrane,(32+side*5,36),(32+side*14,tip),2); draw134.line(surf,ink,(32+side*5,36),(32+side*25,41),2)
    draw134.ellipse(surf,ink,(22,23,20,30));draw134.ellipse(surf,(107,61,151),(24,25,16,26))
    draw134.polygon(surf,ink,[(21,32),(20,13),(30,23),(34,23),(44,13),(43,32)])
    draw134.polygon(surf,membrane,[(23,18),(25,29),(29,25)]); draw134.polygon(surf,membrane,[(41,18),(39,29),(35,25)])
    draw134.ellipse(surf,(167,113,206),(22,25,20,19))
    for x in (27,37):draw134.circle(surf,(255,228,92),(x,32),3);draw134.circle(surf,ink,(x,32),1)
    draw134.polygon(surf,(255,245,233),[(28,39),(31,39),(30,43)])
    draw134.polygon(surf,(255,245,233),[(33,39),(36,39),(34,43)])
    return pygame.transform.flip(surf,True,False) if facing<0 else surf
# 5.2 single-player expansion: Poco, buffies, individual gadget cooldowns.

# ===== src/brawlers/poco_support.py =====
GADGETS['포코']=[('소리굽쇠','자신과 주변 아군 HP 1,400씩 3회 회복'),('보호의 선율','4초간 상태이상 제거 및 면역')]
GADGETS['보'][1]=('와이어 함정','설치한 지뢰를 1.15초 후 폭발')
STAR_NAMES['포코']=('뮤직 테라피','불협화음')
STAR_DESCRIPTIONS['포코']=('일반 공격 아군 HP 회복량 800 증가 (총 1,200)','특수 공격이 적에게 1,520 피해')
POCO_BUFFIES={('gadget',0):'버피: 회복 범위 내 팀원 재장전 속도 25% 증가',('gadget',1):'버피: 범위 20% 증가, 지속시간 2초 증가 (총 6초)',('star',0):'버피: 체력이 가득 찬 아군 명중 시 그 아군의 일반 공격 특수 공격 충전율 3초간 10% 증가',('star',1):'버피: 특수 공격에 맞은 적 0.5초간 침묵'}
def showdown_boxes(obstacles,fighters):
    result=[]
    def accept(pos):
        if not valid_position(pos,18,obstacles,fighters):return
        if any(pos.distance_squared_to(f.pos)<65**2 for f in fighters):return
        if any(pos.distance_squared_to(o['pos'])<60**2 for o in result):return
        result.append(dict(pos=pos,hp=8500,team=-1,r=18))
    for _ in range(1800):
        accept(pygame.Vector2(random.randint(ARENA.left+45,ARENA.right-45),random.randint(ARENA.top+45,ARENA.bottom-45)))
        if len(result)==SHOWDOWN_BOXES:return result
    for y in range(ARENA.top+45,ARENA.bottom-44,30):
        for x in range(ARENA.left+45,ARENA.right-44,30):
            accept(pygame.Vector2(x,y))
            if len(result)==SHOWDOWN_BOXES:return result
    raise ValueError('쇼다운: 상자 20개를 배치할 공간이 부족합니다.')
def reset_poco_status(f):
    f.music_buff=0.;f.silence_timer=0.;f.poco_field=0.;f.poco_tick=0.;f.poco_pulses=0;f.poco_protect=0.
def poco_in_field(f,attr,radius):
    return any(a.alive and a.name=='포코' and a.team==f.team and getattr(a,attr,0)>0 and a.pos.distance_squared_to(f.pos)<=radius*radius for a in active_fighters)
def poco_reload_active(f):return poco_in_field(f,'poco_field',POCO_GADGET_RADIUS)
def poco_immune(f):return poco_in_field(f,'poco_protect',POCO_GADGET_RADIUS*1.2)
def clear_poco_status(f):
    if not f.alive or not (poco_immune(f) or getattr(f,"respawn_protection",0)>0):return
    f.stun_timer=0.;f.slow_timer=0.;f.burn_timer=0.;f.silence_timer=0.;f.knockback_timer=0.
    clear_candy_status(f)
    clear_spark_debuffs(f)
    if getattr(f,"respawn_protection",0)>0:f.lift_timer=f.root_timer=0.
def poco_heal(source,target,amount):
    return heal_fighter(target,amount,source=source)
def tick_poco_fields(fighters,dt):
    for f in fighters:
        if not f.alive:reset_poco_status(f);continue
        f.music_buff=max(0.,getattr(f,'music_buff',0)-dt);f.silence_timer=max(0.,getattr(f,'silence_timer',0)-dt)
        if f.name!='포코':continue
        if f.poco_field>0:
            f.poco_tick-=dt
            while f.poco_pulses>0 and f.poco_tick<=1e-8:
                f.poco_pulses-=1;f.poco_tick+=1
                for ally in fighters:
                    if ally.alive and ally.team==f.team and ally.pos.distance_squared_to(f.pos)<=POCO_GADGET_RADIUS**2:
                        poco_heal(f,ally,1400);add_effect(ally.pos,20,(100,255,145),.3,2)
            f.poco_field=max(0.,f.poco_field-dt)
        f.poco_protect=max(0.,f.poco_protect-dt)
    for f in fighters:clear_poco_status(f)
def bush_rects(obstacles):
    if not isinstance(obstacles,ObstacleList):return tuple(o.rect for o in obstacles if o.bush)
    result=obstacles._index.get('bush_rects')
    if result is None:
        result=tuple(o.rect for o in obstacles if o.bush);obstacles._index['bush_rects']=result
    return result
def wall_blocks(a,b,obstacles):
    if not isinstance(a,pygame.Vector2):a=pygame.Vector2(a)
    if not isinstance(b,pygame.Vector2):b=pygame.Vector2(b)
    candidates=obstacles.sweep_candidates(a,b,0) if isinstance(obstacles,ObstacleList) else obstacles
    return any(not o.bush and o.kind!='water' and swept_circle_rect(a,b,0,o.rect) is not None for o in candidates)
class PocoWave:
    # A single swept fan: multiple targets, one hit per target, no overlapping pellet damage.
    def __init__(self,owner,target,ultimate=False):
        self.owner=owner;self.team=owner.team;self.origin=owner.pos.copy();self.pos=self.origin.copy()
        self.heading=direction(self.origin,target);self.speed=500.1 if ultimate else 249.9
        self.vel=self.heading*self.speed;self.radius=15;self.reach=279.9 if ultimate else 210
        self.life=self.reach/self.speed;self.travel=0.;self.ultimate=ultimate;self.pierce=True
        self.hyper=hyper_on(owner);self.half_angle=90 if self.hyper and not ultimate else 32.5
        self.damage=((1520 if owner.star==1 else 0) if ultimate else owner.damage)*hyper_damage(owner)
        self.healing=4200 if ultimate else (1200 if owner.star==0 else 400)
        self.rays=tuple(self.heading.rotate(-self.half_angle+i*self.half_angle/6) for i in range(13));self.star=owner.star;self.hit_targets=set();self.objective_hits=set();self.color=(102,255,145) if ultimate else (255,224,99)
    def touches(self,pos,r,previous):
        delta=pos-self.origin;dist=delta.length();pad=r+self.radius
        if dist>self.travel+pad or dist+pad<previous or dist>self.reach+pad:return False
        if dist<=pad:return True
        angle=abs(self.heading.angle_to(delta));angle=min(angle,360-angle)
        return angle<=self.half_angle+math.degrees(math.asin(min(1,pad/dist)))
    def update(self,dt,obstacles,fighters,bears):
        barriers=active_windmills(fighters) if not self.ultimate else ()
        previous=self.travel;self.travel=min(self.reach,self.travel+self.speed*dt);self.pos=self.origin+self.heading*self.travel
        self.life=max(0.,(self.reach-self.travel)/self.speed)
        for target in fighters+bears:
            if not target.alive or target is self.owner or target in self.hit_targets or not self.touches(target.pos,target.radius,previous):continue
            if not self.ultimate and wall_blocks(self.origin,target.pos,obstacles):continue
            self.hit_targets.add(target)
            if target.team==self.team:
                full=target.hp>=target.max_hp
                hyper_heal(self.owner,target,self.healing,self.hyper and self.ultimate)
                if not self.ultimate and self.star==0 and full and isinstance(target,Fighter):target.music_buff=3.
            elif self.damage>0:
                if barriers and windmill_blocks_path(self.team,self.origin,target.pos,self.radius,barriers):continue
                if getattr(target,"deflect",0)>0:target.charge_super(5);continue
                actual=target.hurt(self.damage,self.owner)
                if actual>0:
                    if not self.ultimate:normal_charge(self.owner,20.8)
                    elif self.star==1 and isinstance(target,Fighter) and not poco_immune(target):target.silence_timer=max(getattr(target,'silence_timer',0),.5)
        if self.damage>0:
            for o in active_objectives:
                if o.get('hp',0)<=0 or o.get('team')==self.team or id(o) in self.objective_hits or not self.touches(o['pos'],o['r'],previous):continue
                if not self.ultimate and wall_blocks(self.origin,o['pos'],obstacles):continue
                self.objective_hits.add(id(o));damage_objective(o,self.damage*attack_scale(self.owner))
                if o['hp']==0 and o['team']==-1:active_cubes.append(PowerCube(o['pos']));debris(o['pos'])
            for t in current_totems:
                if not t.alive or t.team==self.team or t in self.hit_targets or not self.touches(t.pos,t.radius,previous):continue
                if not self.ultimate and wall_blocks(self.origin,t.pos,obstacles):continue
                self.hit_targets.add(t);t.hurt(self.damage,self.owner)
        return self.travel<self.reach
    def draw(self):
        points=[self.origin+v*self.travel for v in self.rays]
        for i,(a,b) in enumerate(zip(points,points[1:])):
            if self.ultimate or not wall_blocks(self.origin,(a+b)*.5,current_obstacles):
                smooth_draw132.line(screen,(39,114,79) if self.ultimate else (115,71,37),a,b,11)
                smooth_draw132.line(screen,self.color,a,b,7)
                smooth_draw132.line(screen,(229,255,215) if self.ultimate else (255,250,195),a,b,2)
        for i in (1,3,6,9,11):
            p=points[i]
            if not self.ultimate and wall_blocks(self.origin,p,current_obstacles):continue
            x,y=p;smooth_draw132.ellipse(screen,self.color,(x-7,y-3,14,9));smooth_draw132.line(screen,self.color,(x+5,y),(x+5,y-17),3);smooth_draw132.line(screen,self.color,(x+5,y-17),(x+13,y-13),3)
            if self.ultimate:CombatVisuals.star(screen,p- pygame.Vector2(0,24),5,(220,255,226))
def ai_poco(bot,fighters,bears,dt,obstacles,shots):
    if bot.name!='포코' or not bot.alive or bot.stun_timer or bot.jump_timer or bot.knockback_timer:return ai_mode_combat(bot,fighters,bears,dt,obstacles,shots)
    allies=[a for a in fighters if a.alive and a.team==bot.team and a is not bot]
    injured=[a for a in allies if a.hp<a.max_hp*.7]
    patient=min(injured,key=lambda a:a.hp/a.max_hp,default=None)
    enemy=get_target(bot,fighters,bears)
    if bot.super_charge>=100 and (bot.hp<bot.max_hp*.65 or (patient and distance(bot.pos,patient.pos)<=279.9)):
        bot.use_super(patient.pos if patient and distance(bot.pos,patient.pos)<=279.9 else enemy.pos if enemy else bot.pos+pygame.Vector2(1,0),shots,fighters,bears)
    nearby=[a for a in [bot]+allies if distance(bot.pos,a.pos)<=POCO_GADGET_RADIUS*(1.2 if bot.gadget_choice==1 else 1)]
    if bot.gadget_cd<=0 and (any(a.hp<a.max_hp*.65 for a in nearby) if bot.gadget_choice==0 else any(a.stun_timer or a.slow_timer or a.burn_timer or a.silence_timer for a in nearby)):
        bot.use_gadget(bot.pos,bears,fighters)
    if patient and bot.hp>bot.max_hp*.3 and distance(bot.pos,patient.pos)<=210 and not wall_blocks(bot.pos,patient.pos,obstacles) and normal_attack_ready(bot):
        if random.random()<dt*(.85,5,40)[difficulty]:bot.attack(patient.pos,shots,fighters,bears)
    return ai_mode_combat(bot,fighters,bears,dt,obstacles,shots)

# ===== src/data/buffies.py =====
BUFFIES={
 '셸리':('돌진 중 피해를 받지 않습니다.','강화 평타 명중마다 30% 둔화 0.5초 추가','특수 공격 사거리 끝에 2초간 불길 생성, 초당 720 피해','밴드에이드 발동 시 3초간 이동 속도 15% 증가'),
 '니타':('곰의 다음 명중 공격 피해량 50% 증가 (1,200)','니타와 곰이 0.5초간 무적','이 능력으로 니타와 곰 각각 최대 2,000 초과 회복','곰 소환 시 니타 재장전 속도 3초간 25% 증가'),
 '모티스':('HP 50% 이하인 적에게 30% 추가 피해 (2,600)','박쥐 접촉 시 1,520 피해, 실제 피해량만큼 회복','적 브롤러 처치마다 최대 HP 500 증가 및 500 추가 회복, 사망까지 중첩','장거리 돌진 중 받는 피해 35% 감소'),
 '보':('토템 효과 반경 5.33타일에서 8타일로 증가','원격 폭발 지뢰의 폭발 반경 50% 증가 (3타일)','덤불 속에서 공격해도 은신 유지 (근접 탐지는 가능)','지뢰 설치 투사체 속도 50% 증가'),
 '엘 프리모':('적을 내리꽂는 지점에 1,000 광역 피해, 궁 충전 없음','투사체 1개 파괴마다 특수 공격 5% 충전','불타는 적에게 주먹 명중 시 화상 4초로 갱신 (최대 4초)','이동 속도 증가 중 받는 피해 15% 감소'),
 '포코':tuple(POCO_BUFFIES[k].removeprefix('버피: ') for k in [('gadget',0),('gadget',1),('star',0),('star',1)])}
GADGETS.update({'셸리':[('빨리 감기','3.33타일 돌진, 탄약 3개 충전'),('집중 사격','5초간 사거리 10타일, 공격 각도 10도')],
 '니타':[('곰 발톱','1초 후 곰 주변 적 1초 기절'),('인조 모피','곰이 3초간 받는 피해 35% 감소')],
 '모티스':[('콤보 스피너','주변 적에게 2,000 피해, 궁 충전 없음'),('밤의 제왕','박쥐로 변신, 무적 상태로 벽과 물 통과')],
 '보':[('슈퍼 토템','범위 내 아군 궁극기 충전율 50% 증가'),('와이어 함정','설치한 지뢰를 1.15초 후 원격 폭발')],
 '엘 프리모':[('보충제 던지기','전방 돌진 후 적을 뒤로 던짐'),('유성우 벨트','1초간 적 투사체 파괴')]})
def overheal(f,amount,*,source=None):
    if not f.alive or is_shadow(f) or getattr(f,"pve_robot",False):return 0
    actual=max(0,min(amount*recovery_scale(f),f.max_hp+2000-f.hp));f.hp+=actual
    if actual:
        add_popup(f.pos,f'+{int(actual)} HP',(100,235,255))
        record_healing(f if source is None else source,actual)
    return actual
fire_zones=[]

# ===== src/combat/fire_zones.py =====
def tick_fire_zones(fighters,bears,dt):
    targets=fighters+bears
    fire_zones[:]=[z for z in fire_zones if z.update(targets,dt)]
def hide_bo_attack(f,previous):
    if f.name=='보' and f.star==0 and any(o.bush and o.rect.collidepoint(f.pos) for o in current_obstacles):f.reveal=previous
# Store settings independently for every brawler, including after restarting.

# ===== src/ui/lobby.py =====
for n in NAMES:
    data=profile['brawlers'][n]
    for key in ('gadget','star'):
        data[key]=data.get(key,0) if data.get(key,0) in (0,1) else 0
settings=profile.setdefault('settings',{})
if not isinstance(settings,dict):settings={};profile['settings']=settings
if settings.get('selected')=='볼트':settings['selected']='스파크'
SPARK_STOP_MODES=(('space','스페이스바'),('click','마우스 클릭'),('both','둘 다 사용'))

def spark_stop_mode():
    value=profile['brawlers']['스파크'].get('stop_mode','both')
    return value if value in ('space','click','both') else 'both'

def spark_stop_enabled(method):
    return spark_stop_mode() in (method,'both')

def set_spark_stop_mode(value):
    if value not in ('space','click','both'):return False
    profile['brawlers']['스파크']['stop_mode']=value
    return True

def banned_brawlers(side):
    raw=settings.get('ban_'+side,[])
    if not isinstance(raw,list):return set()
    valid={n for n in raw if n in NAMES}
    return valid if len(valid)<len(NAMES) else valid-{NAMES[0]}

def toggle_ban(side,name):
    banned=banned_brawlers(side)
    if name in banned:banned.remove(name)
    elif name in NAMES and len(banned)<len(NAMES)-1:banned.add(name)
    else:return False
    settings['ban_'+side]=[n for n in NAMES if n in banned];save_profile();return True

def random_bot_name(side,used,reserved=()):
    pool=[n for n in NAMES if n not in banned_brawlers(side)]
    available=[n for n in pool if n not in used and n not in reserved]
    name=random.choice(available or [n for n in pool if n not in used] or pool)
    used.add(name);return name

def team_slots70(side,mode=None):
    count={'ally':2,'enemy':3,'big_hunters':5,'big_boss':1}[side]
    key='ai_'+side if mode is None or mode=='빅 게임' else 'ai_'+mode+'_'+side
    raw=settings.get(key,settings.get('ai_'+side,[]))
    if not isinstance(raw,list):raw=[]
    return [raw[i] if i<len(raw) and raw[i] in (*NAMES,'없음') else None for i in range(count)]

def team_bot_name(side,index,used,count,mode=None,ban_side=None,required=False):
    slots=team_slots70(side,mode)[:count];name=slots[index];ban_side=ban_side or side
    if name=='없음' and not required:return None
    if name in NAMES and name not in banned_brawlers(ban_side):used.add(name);return name
    return random_bot_name(ban_side,used,slots)

def set_team_bot70(side,index,name,mode=None):
    slots=team_slots70(side,mode);slots[index]=name if name in (*NAMES,'없음') else None
    key='ai_'+side if mode is None or mode=='빅 게임' else 'ai_'+mode+'_'+side
    settings[key]=slots;save_profile()

def opponent_count71(mode):
    limit=9 if mode=='쇼다운' else 4
    value=settings.get('opponents_'+mode,limit)
    return max(0,min(limit,value)) if type(value) is int else limit
def team_layout70(mode):
    if mode=='빅 게임':return [('big_boss',0)]+[('big_hunters',i) for i in range(5)]
    if mode in PVE_MODES:return [('ally',0),('ally',1)]
    if mode=='1대1':return [('enemy',0)]
    if mode=='듀오 쇼다운':return [('ally',0)]
    if mode in ('쇼다운','연습장'):return []
    return [('ally',0),('ally',1),('enemy',0),('enemy',1),('enemy',2)]
def end_countdown70(mode,elapsed,overtime,gem_winner,gem_countdown):
    if mode in PVE_MODES:return None
    if mode=='젬 그랩' and gem_winner is not None:
        return max(0,math.ceil(gem_countdown)),('블루 승리' if gem_winner==0 else '레드 승리'),(112,208,255) if gem_winner==0 else (255,125,145)
    if mode not in ('쇼다운','듀오 쇼다운','연습장',*ROUND_MODES):
        remaining=(BIG_MATCH_TIME if mode=="빅 게임" else 150 if mode=="바스켓 브롤" else 240 if overtime else 180)-elapsed
        if remaining<=10:return max(0,math.ceil(remaining)),'종료까지',YELLOW
    return None
def remember_menu(selected,mode):
    settings.update(selected=selected,mode=mode,difficulty=difficulty,map=map_choice,camera=camera_enabled)
    save_profile()
@lru_cache(maxsize=96)
def lobby_sprite(n,size):
    sprite=character_art_hd(n,1,0,False)
    return native_scale134(sprite,(size,size))
@lru_cache(maxsize=256)
def wrap_text(text,font,width):
    lines=[];line=''
    for ch in text:
        if line and font.size(line+ch)[0]>width:lines.append(line.rstrip());line=ch.lstrip()
        else:line+=ch
    if line:lines.append(line)
    return lines
# Shared character detail metadata. New brawlers should register their traits here.
PASSIVE_INFO = {
    '엘 프리모': ('피해 충전', '실제 HP 피해 300당 궁극기 1% 충전.', '피격 충전 특성은 계승하지만 그림자는 궁극기를 사용할 수 없습니다.'),
    '모티스': ('장거리 돌진', '기본 4.5초 충전 시 평타 돌진 사거리 증가.', '장거리 돌진은 그림자도 사용합니다. 스타파워의 2.5초 강화는 제외됩니다.'),
    '포코': ('아군 치유', '일반 공격으로 범위 내 아군 HP 400 회복.', '기본 치유 효과를 계승합니다. 그림자는 치유 대상이 될 수 없습니다.'),
    '파이퍼': ('거리 비례 피해', '일반 공격 피해가 거리에 따라 720~3,600으로 증가.', '거리 비례 피해 계산을 계승하며 그림자 피해 배율이 적용됩니다.'),
    '미나': ('3단 콤보', '세 단계의 평타와 이동 방향 돌진. 콤보 유지 1.35초.', '콤보와 일반 공격 돌진을 계승합니다.'),
    '에드거': ('시간 충전 / 흡혈', '초당 궁극기 3.33% 충전. 평타 실제 피해의 35% 흡혈.', '흡혈은 유지하지만 그림자의 궁극기 및 하이퍼차지 충전은 제한됩니다.'),
    '메그': ('메카 / 본체', '메카 파괴 시 본체로 전환하고 본체 평타 사용.', '복제 시 메카 또는 본체 폼을 계승합니다. 메카 파괴 시 본체로 전환합니다.'),
    '스타 노바': ('변신 중 흡혈', '궁극기로 7초 변신. 변신 평타는 실제 피해량의 30% 흡혈.', '그림자는 기본 폼만 복제하며 변신할 수 없습니다.'),
    '시리우스': ('그림자 수집 / 시간', '평타 4회 명중마다 그림자 수집. 궁극기 초당 75% 자동 충전.', '그림자는 외부 치유 불가. 자신의 평타 흡혈과 그림자 지배자 가젯만 회복 허용.'),
    '더그': ('회복 충전', '평타 실제 아군 회복 9,600당 궁극기 100%. 자연회복 제외.', '광역 아군 치유를 계승합니다. 그림자 치유와 자기 회복 스타파워는 제외됩니다.'),
}

def passive_info(name):
    return PASSIVE_INFO.get(name,('별도 고유 특성 없음','일반 공격과 스킬은 상세 설정에서 확인하세요.','기본 일반 공격의 고유 효과를 계승합니다.'))

def menu():
    global difficulty, star_choice, map_choice, camera_enabled, BATTLE_FPS, camera_zoom, graphics_level
    selected=settings.get('selected',NAMES[0]);selected=selected if selected in NAMES else NAMES[0]
    mode=settings.get('mode',MODES[0]);mode=mode if mode in MODES else MODES[0]
    difficulty=settings.get('difficulty',1);difficulty=difficulty if difficulty in (0,1,2) else 1
    map_choice=settings.get('map',map_choice);map_choice=map_choice if map_choice in ('기본','랜덤','사용자 맵',*MAP_PACK120) and (map_choice!='사용자 맵' or custom_map_saved) else '랜덤'
    camera_enabled=bool(settings.get('camera',camera_enabled));page='home';detail=selected;scroll=0;query='';typing=False;sort=0;gear_slot=0;gear_back='detail';team_slot=None;ban_side='enemy'
    def launch(m):
        global star_choice
        data=profile['brawlers'][selected];star_choice=data['star'];remember_menu(selected,m)
        return m,selected,data['gadget']
    while True:
        clock.tick(60);screen.blit(ui_background("purple" if page=="hyper" else "blue"),(0,0));buttons=[]
        cursor=logical_mouse(pygame.mouse.get_pos())
        def btn(x,y,w,h,label,kind,value=None,on=False,color=None,icon=None,font=None):
            r=pygame.Rect(x,y,w,h)
            ui_button(r,label,color or (UI_BLUE if on else (48,81,148)),on,icon,r.collidepoint(cursor),font)
            buttons.append((r,kind,value));return r
        def heading(title):
            smooth_draw132.rect(screen,(18,29,73),(0,0,WIDTH,79));smooth_draw132.line(screen,(10,17,39),(0,79),(WIDTH,79),4)
            smooth_draw132.line(screen,(75,147,238),(145,76),(WIDTH-145,76),2)
            ui_label(title,500,40,WHITE,UI_TITLE)
            btn(18,15,112,46,'뒤로','back',icon='back')
        if page=='home':
            LobbyPresentation.draw(selected,mode,btn,buttons)
        elif page=='roster':
            heading('브롤러');ui_label(f'{len(NAMES)} / {len(NAMES)}',920,40,UI_GOLD,FONT)
            btn(20,93,390,42,('검색: '+query) if query else '브롤러 이름 검색','search',on=typing)
            btn(425,93,190,42,['기본순','이름순','트로피순'][sort],'sort')
            names=[n for n in NAMES if query.casefold() in n.casefold()]
            if sort==1:names.sort()
            if sort==2:names.sort(key=lambda n:profile['brawlers'][n]['trophies'],reverse=True)
            scroll=int(clamp(scroll,0,max(0,math.ceil(len(names)/4)*165-510)))
            clip=pygame.Rect(15,150,970,510);screen.set_clip(clip)
            for i,n in enumerate(names):
                x=20+i%4*245;y=155+i//4*165-scroll;r=pygame.Rect(x,y,235,155)
                if not r.colliderect(clip):continue
                col=BRAWLERS[n]['color'];base=tuple(max(30,int(c*.62)) for c in col)
                ui_card(r,base,n==selected)
                smooth_draw132.rect(screen,ui_shade(base,-30),(x+5,y+112,225,38),border_radius=6)
                ui_label('LV 11',x+13,y+10,WHITE,UI_SMALL,False)
                ui_put_icon('trophy',x+158,y+20,19,UI_GOLD);ui_label(profile['brawlers'][n]['trophies'],x+175,y+10,WHITE,UI_SMALL,False,width=48)
                smooth_draw132.circle(screen,ui_shade(base,27),(x+117,y+60),47)
                smooth_draw132.circle(screen,ui_shade(base,-30),(x+117,y+60),47,2)
                screen.blit(lobby_sprite(n,100),(x+67,y+7));ui_label(n,x+117,y+109,WHITE,FONT)
                ui_label(ROLES[n],x+117,y+138,(220,234,255),UI_SMALL)
                if n==selected:ui_put_icon('check',x+212,y+84,27,UI_GOLD)
                buttons.append((r.clip(clip),'detail',n))
            screen.set_clip(None)
            if not names:draw_text('검색 결과 없음',500,310,WHITE,FONT,True)
            draw_text('마우스 휠: 스크롤   브롤러 클릭: 상세 설정',500,678,WHITE,SMALL,True)
        elif page=='detail':
            heading(detail);data=profile['brawlers'][detail];stats=BRAWLERS[detail]
            ui_card((25,95,230,450),(33,71,141));screen.blit(lobby_sprite(detail,170),(55,103));ui_label('LV 11 · '+ROLES[detail],140,285,UI_GOLD,FONT)
            for j,line in enumerate([f"HP {stats['hp']:,}",f"공격력 {stats['damage']:,}",f"이동 {stats['speed']*.6/30:.2f}타일/초",f"사거리 {stats['range']/30:.2f}타일",f"재장전 {RELOAD[detail]}초",f"★ {data['trophies']}"]):ui_label(line,45,307+j*24,WHITE,FONT,False,width=195)
            attack_names={'셸리':('산탄총 · 680×5','슈퍼 쉘 · 720×9'),'니타':('포효 · 1,920','곰 소환 · HP 8,600'),'모티스':('삽 스윙 · 2,000','피의 축제 · 1,800 및 흡혈'),'보':('독수리 화살 · 1,400×3','여우 사냥 · 2,880×3'),'엘 프리모':('분노의 주먹 · 760×4','플라잉 엘보 드롭 · 1,920'),'포코':('파워 코드 · 1,520 / 회복 400','앙코르 · 회복 4,200'),'발리':('병 투척 · 1,600×2','라스트 콜 · 1,600×4'),'파이퍼':('건브렐라 · 720~3,600','팡팡팡 · 1,800×4'),'미나':('카포에라 콤보 · 1,600/2,000/3,600','허리케인 3000 · 2,000'),'에드거':('파이트 클럽 · 1,080×2 / 흡혈 35%','스피드 볼트 · 자동 충전 3.33%/초'),'메그':('군중 제어 300×16 / 목표 조준 600×2','강철 팔뚝 3,400 / 거대 메카 3,000'),'스타 노바':('노바 헤어, 발사! · 960×2','노바 크리스털 · 변신 검 공격 2,200')}
            attack_names.update({'서지':('정의의 주스 · 2,360 / 분열 1,180','파티 트릭 · 2,000 / 4단계 성장'),'데미안':('파워 트리오 · 1,600 / 1,760 + 800','모쉬핏 · 스피커 10세트 / 충돌 800')})
            for j,line in enumerate(attack_names.get(detail,('전기 덩어리 · 2,200 (탄약 1)','정지탄 방전 · 3,000 / 이동불가 1.5초') if detail=='스파크' else ('일반 공격','특수 공격'))):
                ui_card((275,87+j*33,700,29),(37,74,146) if j==0 else (145,105,33),radius=6);ui_label(line,625,101+j*33,WHITE,SMALL,width=675)
            for i in range(4):
                k='gadget' if i<2 else 'star';idx=i%2;name,desc=GADGETS[detail][idx] if i<2 else (STAR_NAMES[detail][idx],STAR_DESCRIPTIONS[detail][idx]);on=data[k]==idx
                r=pygame.Rect(275,157+i*106,700,99);bgc=((31,143,72) if on else (38,82,65)) if i<2 else ((168,118,30) if on else (92,71,38))
                ui_card(r,bgc,on)
                ui_put_icon('gadget' if i<2 else 'star',r.right-28,r.y+22,29,WHITE)
                if on:ui_put_icon('check',r.right-65,r.y+22,25,UI_GOLD)
                label=('[가젯] ' if i<2 else '[스타파워] ')+name+(f' ({GADGET_COOLDOWNS[detail][idx]}초)' if i<2 else '')+('  ✓' if on else '')
                ui_label(label,r.x+12,r.y+7,WHITE,FONT,False,width=600)
                y=r.y+34
                for line in wrap_text(desc,SMALL,676):draw_text(line,r.x+12,y,WHITE,SMALL);y+=18
                for line in wrap_text('버피: '+BUFFIES[detail][i],SMALL,676) if detail in BUFFIES else []:draw_text(line,r.x+12,y,(193,255,202) if i<2 else (255,233,155),SMALL);y+=18
                buttons.append((r,k,idx))
            trait,_,_=passive_info(detail)
            ui_label('고유 특성 / 패시브',140,461,UI_GOLD,SMALL,width=210)
            ui_label(trait,140,485,WHITE,SMALL,width=210)
            ui_label(record_text(detail),145,514,UI_GOLD,SMALL,width=210)
            if detail=='스파크':
                ui_label('탄환 정지 조작 설정',625,586,UI_GOLD,SMALL,width=700)
                for i,(value,label) in enumerate(SPARK_STOP_MODES):
                    btn(275+i*235,600,230,34,label,'spark_stop_mode',value,on=spark_stop_mode()==value,font=SMALL)
                btn(275,642,700,44,'이 브롤러 선택','choose',color=(184,137,26))
            else:btn(275,595,700,64,'이 브롤러 선택','choose',color=(184,137,26))
            btn(25,552,230,40,'패시브 상세 정보','passive_info',color=(39,119,152),font=SMALL)
            btn(25,596,230,39,'하이퍼차지 정보','hyper_info',color=(107,56,169),font=SMALL)
            btn(25,642,230,44,'기어 설정','gears',color=(36,141,190),icon='gadget')
            ui_label('버피 상시 적용' if detail in BUFFIES else '버피 없음',145,537,UI_GOLD,UI_SMALL)
        elif page=='passive':
            heading(detail+' · 고유 특성')
            trait,desc,copy=passive_info(detail)
            ui_card((30,100,240,450),(33,71,141));screen.blit(lobby_sprite(detail,210),(45,145))
            ui_label(detail,150,395,WHITE,UI_TITLE,width=220)
            ui_card((290,100,680,200),(39,95,143));ui_label(trait,315,121,UI_GOLD,UI_MED,False,width=630)
            for j,line in enumerate(wrap_text(desc,FONT,625)):ui_label(line,315,175+j*28,WHITE,FONT,False)
            ui_card((290,320,680,230),(77,48,129));ui_label('시리우스 그림자 복제',315,341,(230,190,255),UI_MED,False)
            for j,line in enumerate(wrap_text(copy,FONT,625)):ui_label(line,315,395+j*28,WHITE,FONT,False)
            btn(325,600,350,55,'상세 설정으로 돌아가기','hyper_back')
        elif page=='gears':
            heading(detail+' · 기어');data=profile['brawlers'][detail]
            ui_label('기어 슬롯을 선택하고 아래 기어를 장착하세요.',500,108,WHITE,FONT)
            for i in range(2):
                btn(35+i*480,135,450,64,f'기어 {i+1}: '+(data['gears'][i] or '미장착'),'gear_slot',i,on=gear_slot==i,color=(40,133,191),icon='gadget')
            for i,name in enumerate(GEAR_NAMES):
                x=25+i%3*325;y=225+i//3*158;col,ico,desc=GEAR_INFO[name]
                r=ui_card((x,y,300,143),col,name in data['gears']);buttons.append((r,'equip_gear',name))
                ui_put_icon(ico,x+35,y+33,36);ui_label(name,x+62,y+11,WHITE,FONT,False,width=222)
                for j,line in enumerate(wrap_text(desc,SMALL,270)):ui_label(line,x+15,y+59+j*19,WHITE,SMALL,False)
                if name in data['gears']:ui_label(f'슬롯 {data["gears"].index(name)+1} 장착 중',x+150,y+123,UI_GOLD,UI_SMALL)
                else:ui_label('선택하여 장착',x+150,y+123,WHITE,UI_SMALL)
            btn(35,560,450,64,'선택 슬롯 해제','unequip_gear',color=(108,70,98))
            btn(515,560,450,64,'완료','gear_done',color=(184,137,26))
            ui_label('무료 장착 · 중복 장착 불가 · 자동 저장',500,655,WHITE,SMALL)
        elif page=='hyper':
            heading('하이퍼차지');name,rate,desc,buff=HYPER[detail]
            ui_card((155,95,690,259),(103,54,173));screen.blit(lobby_sprite(detail,160),(420,100));ui_put_icon('hyper',250,214,78,(235,178,255));ui_put_icon('hyper',750,214,78,(235,178,255));ui_label(name,500,286,(243,213,255),UI_TITLE)
            draw_text(f'충전율 {rate*100:.0f}% · 지속 {hyper_duration(detail):.0f}초 · 속도 +20% · 피해 +5% · 보호막 +5%',500,340,WHITE,FONT,True)
            ui_card((45,375,910,200),(79,40,139));ui_label('강화 특수 공격',70,391,UI_GOLD,FONT,False)
            for i,line in enumerate(wrap_text(desc,FONT,850)):ui_label(line,70,422+i*27,WHITE,FONT,False)
            for i,line in enumerate((wrap_text('버피: '+buff,FONT,850) if buff else ['버피 없음'])):ui_label(line,70,498+i*27,(235,199,255),FONT,False)
            btn(325,600,350,55,'상세 설정으로 돌아가기','hyper_back')
        elif page=='bans':
            heading('브롤러 밴 · AI 전용')
            banned=banned_brawlers(ban_side)
            for i,(side,label) in enumerate((('ally','아군 AI'),('enemy','적군 AI'))):
                btn(30+i*475,95,465,48,label+' · '+str(len(banned_brawlers(side)))+' 밴','ban_side',side,on=ban_side==side)
            ui_label('최소 1명은 허용 · 직접 선택한 플레이어에는 적용하지 않음',500,165,WHITE,SMALL)
            for i,n in enumerate(NAMES):
                x=15+i%8*122;y=190+i//8*157;blocked=n in banned
                r=ui_card((x,y,116,145),(148,45,60) if blocked else (48,81,148),blocked)
                buttons.append((r,'ban_toggle',n));screen.blit(lobby_sprite(n,78),(x+19,y+6))
                ui_label(n,x+58,y+100,WHITE,SMALL);ui_label('밴' if blocked else '허용',x+58,y+123,UI_GOLD if blocked else WHITE,SMALL)
            ui_label('밴된 슬롯 지정은 경기 시작 시 허용된 AI로 대체됩니다.',500,524,WHITE,FONT)
            btn(35,568,450,60,'현재 팀 밴 전체 해제','ban_clear')
            btn(515,568,450,60,'완료 · 저장됨','ban_done',color=UI_GREEN)
        elif page=='team':
            heading('팀 AI 설정 · '+mode)
            layout=team_layout70(mode);config_mode=mode if mode in NEW_MODES else None
            btn(810,15,172,46,'밴 설정','bans',color=(148,45,60),font=SMALL)
            if mode in ('쇼다운','듀오 쇼다운'):
                limit=9 if mode=='쇼다운' else 4
                ui_label(('상대 AI 수' if mode=='쇼다운' else '상대 AI 팀 수')+' · 0은 상대 없음',500,105,WHITE,FONT)
                for count in range(limit+1):
                    btn(30+(count%5)*188,140+(count//5)*64,176,53,str(count),'opponent_count',count,on=opponent_count71(mode)==count)
                if mode=='듀오 쇼다운':
                    n=team_slots70('ally')[0];team_slot=('ally',0)
                    ui_label('아군 AI: '+(n or '무작위'),500,277,WHITE,UI_MED)
                    for i,name in enumerate([None,'없음']+list(NAMES)):
                        x=10+(i%9)*109;y=310+(i//9)*130
                        box=ui_card((x,y,103,120),(48,81,148),n==name);buttons.append((box,'team_pick',name))
                        if name in NAMES:screen.blit(lobby_sprite(name,70),(x+16,y+5))
                        else:ui_label('×' if name else '?',x+51,y+42,UI_GOLD,UI_TITLE)
                        ui_label(name or '무작위',x+51,y+100,WHITE,SMALL)
                btn(325,598,350,60,'완료 · 저장됨','team_done',color=UI_GREEN)
            elif not layout:
                ui_label('이 모드는 팀 AI 설정을 사용하지 않습니다.',500,200,WHITE,UI_MED)
                btn(325,550,350,58,'모드 선택','modes')
            else:
                if team_slot not in layout:team_slot=layout[0]
                fixed=mode in PVE_MODES or mode=='빅 게임'
                ui_label('일반 역할: 추격자 1~4 / 거대 역할: 추격자 1~5' if mode=='빅 게임' else '슬롯 선택 · 무작위 = 랜덤 브롤러' if fixed else '슬롯 선택 · 없음 = AI 제외 / 무작위 = 랜덤 브롤러',500,110,WHITE,FONT)
                card_w=min(192,960//len(layout))
                for i,(side,index) in enumerate(layout):
                    x=round(500-len(layout)*card_w/2+i*card_w);n=team_slots70(side,config_mode)[index];active=(side,index)==team_slot
                    if fixed and n=='없음':n=None
                    label='거대 보스' if side=='big_boss' else ('추격자 ' if side=='big_hunters' else '아군 ' if side=='ally' else '상대 ')+str(index+1)
                    mid=(card_w-10)//2
                    box=ui_card((x,140,card_w-10,130),(42,105,190) if side in ('ally','big_hunters') else (167,58,83),active)
                    buttons.append((box,'team_slot',(side,index)))
                    ui_label(label,x+mid,157,WHITE,SMALL)
                    if n in NAMES:screen.blit(lobby_sprite(n,72),(x+mid-36,173))
                    else:ui_label('×' if n=='없음' else '?',x+mid,207,UI_GOLD,UI_TITLE)
                    ui_label(n or '무작위',x+mid,252,WHITE,SMALL)
                for i,n in enumerate(([None] if fixed else [None,'없음'])+list(NAMES)):
                    x=10+(i%9)*109;y=294+(i//9)*137
                    on=team_slots70(team_slot[0],config_mode)[team_slot[1]]==n
                    box=ui_card((x,y,103,127),(48,81,148),on);buttons.append((box,'team_pick',n))
                    if n in NAMES:screen.blit(lobby_sprite(n,78),(x+12,y+7))
                    else:ui_label('×' if n=='없음' else '?',x+51,y+47,UI_GOLD,UI_TITLE)
                    ui_label(n or '무작위',x+51,y+105,WHITE,SMALL)
                btn(325,598,350,60,'완료 · 저장됨','team_done',color=UI_GREEN)
        elif page=='modes':
            heading('이벤트 선택')
            ui_label('이벤트  ·  '+map_choice,500,111,(214,233,255),FONT)
            cells=tuple(custom_map)
            for i,m in enumerate(MODES):
                x=25+i%3*325;y=126+i//3*103;col,ico,desc=UI_MODES[m]
                r=ui_card((x,y,300,98),col,m==mode);buttons.append((r,'mode',m))
                screen.blit(ui_map_large(m,map_choice,cells),(x+158,y+24));ui_put_icon(ico,x+30,y+20,30)
                ui_label(m,x+54,y+5,WHITE,FONT,False,width=229)
                for j,line in enumerate(wrap_text(desc,SMALL,140)[:2]):ui_label(line,x+14,y+40+j*19,WHITE,SMALL,False)
                ui_label('선택됨' if m==mode else '선택 >',x+76,y+80,UI_GOLD if m==mode else WHITE,UI_SMALL)
            ui_label('모드를 선택하면 로비로 돌아갑니다.',500,646,WHITE,FONT)
        else:
            heading('설정')
            ui_label('게임 난이도',40,115,WHITE,FONT,False)
            for i,n in enumerate(('쉬움','보통','어려움')):btn(40+i*310,150,290,65,n,'difficulty',i,on=difficulty==i)
            ui_label(('느린 반응 · 조준 오차','균형 잡힌 전술','정밀 예측 · 다중 회피 · 집중 공격')[difficulty],500,228,WHITE,SMALL)
            btn(40,245,440,65,'맵: '+map_choice,'map');btn(520,245,440,65,'카메라 '+('ON' if camera_enabled else 'OFF'),'camera')
            btn(40,340,440,65,'전체화면 '+('ON' if fullscreen else 'OFF'),'fullscreen');btn(520,340,440,65,'맵 제작기','editor')
            btn(40,430,280,60,f'FPS {BATTLE_FPS}','fps');btn(360,430,280,60,f'카메라 {camera_zoom:.2f}배','zoom');btn(680,430,280,60,('저사양','일반','고사양')[graphics_level],'graphics')
            btn(40,515,440,55,'내 맵 슬롯: '+slot_names[map_slot],'slot');btn(520,515,440,55,'맵 이름 변경 / 삭제','manage_maps')
            btn(40,590,440,55,'성능 표시 '+('ON' if diagnostics else 'OFF'),'diagnostics')
            btn(520,590,440,55,'골 리플레이 '+('ON' if replay_enabled68() else 'OFF'),'replay')
        present()
        for e in pygame.event.get():
            if e.type==pygame.QUIT:remember_menu(selected,mode);pygame.quit();sys.exit()
            if e.type==pygame.KEYDOWN:
                if e.key==pygame.K_F11:toggle_fullscreen();continue
                if e.key==pygame.K_ESCAPE:
                    if typing:typing=False;pygame.key.stop_text_input()
                    else:page=gear_back if page=='gears' else 'detail' if page in ('hyper','passive') else 'roster' if page=='detail' else 'team' if page=='bans' else 'home'
                    continue
                if typing and page=='roster':
                    if e.key==pygame.K_BACKSPACE:query=query[:-1];scroll=0
                    if e.key==pygame.K_RETURN:typing=False;pygame.key.stop_text_input()
                    continue
                if page=='home' and pygame.K_1<=e.key<=pygame.K_9:return launch(MODES[e.key-pygame.K_1])
            if e.type==pygame.TEXTINPUT and typing and page=='roster':query=(query+e.text)[:30];scroll=0
            if e.type==pygame.MOUSEWHEEL and page=='roster':scroll-=e.y*110
            if e.type==pygame.MOUSEBUTTONDOWN and e.button==1:
                for r,k,v in buttons:
                    if not r.collidepoint(logical_mouse(e.pos)):continue
                    if k!='search' and typing:typing=False;pygame.key.stop_text_input()
                    if k=='back':page=gear_back if page=='gears' else 'detail' if page in ('hyper','passive') else 'roster' if page=='detail' else 'team' if page=='bans' else 'home'
                    elif k in ('gears','home_gears'):
                        gear_back='home' if k=='home_gears' else 'detail'
                        if k=='home_gears':detail=selected
                        gear_slot=0;page='gears'
                    elif k=='team':page='team';team_slot=None
                    elif k=='team_slot':team_slot=v
                    elif k=='team_pick' and team_slot is not None:set_team_bot70(*team_slot,v,mode if mode in NEW_MODES else None)
                    elif k=='bans':page='bans'
                    elif k=='ban_side':ban_side=v
                    elif k=='ban_toggle':toggle_ban(ban_side,v)
                    elif k=='ban_clear':settings['ban_'+ban_side]=[];save_profile()
                    elif k=='ban_done':page='team'
                    elif k=='opponent_count':settings['opponents_'+mode]=v;save_profile()
                    elif k=='team_done':page='home'
                    elif k=='gear_slot':gear_slot=v
                    elif k=='equip_gear':equip_gear(detail,gear_slot,v)
                    elif k=='unequip_gear':equip_gear(detail,gear_slot,None)
                    elif k=='gear_done':page=gear_back
                    elif k=='hyper_info':page='hyper'
                    elif k=='passive_info':page='passive'
                    elif k=='hyper_back':page='detail'
                    elif k=='roster':page='roster';query='';scroll=0
                    elif k=='search':typing=True;pygame.key.start_text_input()
                    elif k=='sort':sort=(sort+1)%3;scroll=0
                    elif k=='detail':detail=v;page='detail'
                    elif k=='edit_selected':detail=selected;page='detail'
                    elif k in ('gadget','star'):profile['brawlers'][detail][k]=v;save_profile()
                    elif k=='spark_stop_mode' and detail=='스파크':set_spark_stop_mode(v)
                    elif k=='choose':selected=detail;page='home'
                    elif k=='modes':page='modes'
                    elif k=='mode':mode=v;page='home'
                    elif k=='boss_difficulty':settings['boss_level']=(boss_level()+1)%len(BOSS_HP);save_profile()
                    elif k=='big_role':settings['big_role']=(int(settings.get('big_role',0))+1)%3;save_profile()
                    elif k=='play':return launch(mode)
                    elif k=='training':return launch('연습장')
                    elif k=='settings':page='settings'
                    elif k=='difficulty':difficulty=v
                    elif k=='map':
                        choices=['랜덤','기본',*MAP_PACK120]+(['사용자 맵'] if custom_map_saved else []);map_choice=choices[(choices.index(map_choice)+1)%len(choices)] if map_choice in choices else choices[0]
                    elif k=='editor':map_editor()
                    elif k=='custom':
                        if not custom_map_saved:map_editor()
                        if custom_map_saved:map_choice='사용자 맵';page='modes'
                    elif k=='camera':camera_enabled=not camera_enabled
                    elif k=='fps':BATTLE_FPS=FPS_OPTIONS[(FPS_OPTIONS.index(BATTLE_FPS)+1)%len(FPS_OPTIONS)];settings['fps']=BATTLE_FPS
                    elif k=='zoom':camera_zoom=ZOOM_OPTIONS[(ZOOM_OPTIONS.index(camera_zoom)+1)%len(ZOOM_OPTIONS)];settings['zoom']=camera_zoom
                    elif k=='graphics':graphics_level=(graphics_level+1)%3;settings['graphics']=graphics_level
                    elif k=='diagnostics':toggle_diagnostics()
                    elif k=='replay':toggle_replay68()
                    elif k=='slot':select_map_slot((map_slot+1)%len(slot_names))
                    elif k=='manage_maps':manage_map_slots()
                    elif k=='fullscreen':toggle_fullscreen()
                    elif k=='skin':profile['brawlers'][selected]['skin']=(int(profile['brawlers'][selected]['skin'])+1)%4
                    remember_menu(selected,mode);break

# ===== src/combat/hypercharge.py =====
PURPLE=(194,111,255)
def hyper_on(f):return getattr(f,'hyper_timer',0)>0
def hyper_damage(f):return (1.05 if hyper_on(f) else 1.)*gear_damage(f)
def activate_hyper(f):
    if fear_active(f) or getattr(f,"rebuild_timer",0)>0 or is_shadow(f) or is_floating(f) or getattr(f,"lift_timer",0)>0 or f.name not in HYPER or not f.alive or f.hyper_charge<100-1e-7 or hyper_on(f) or f.stun_timer>0 or f.silence_timer>0:return False
    f.hyper_charge=0.;f.hyper_timer=hyper_duration(f);f.hyper_cycle+=1;add_effect(f.pos,55,PURPLE,.6,5);return True
def drop_knocked_ball(f,ball=None):
    ball=active_ball if ball is None else ball
    if ball is not None and ball.owner is f:
        if f.alive and (getattr(f,'respawn_protection',0)>0 or poco_immune(f)):return
        ball.owner=None;ball.vel.update(0,0);ball.last_kicker=f;ball.pickup_lock=max(.45,f.knockback_timer+.1)

# ===== src/combat/fire_and_ghosts.py =====
class ImpactFire:
    # One cast owns all impact points, so overlapping flames cannot stack.
    def __init__(self,owner):self.owner=owner;self.points=[];self.pending=0;self.ticks={}
    def add(self,pos):self.points.append((pos.copy(),2.))
    def update(self,targets,dt):
        if self.points:
            for t in targets:
                if not t.alive or t.team==self.owner.team:continue
                remaining=max((left for p,left in self.points if p.distance_squared_to(t.pos)<=(18+t.radius)**2),default=0.)
                if remaining>0:
                    value=self.ticks.get(t,0)+min(dt,remaining)
                    if value>=1-1e-7:t.hurt(720,self.owner);value-=1
                    self.ticks[t]=max(0,value)
                else:self.ticks.pop(t,None)
            for o in active_objectives:
                if not is_enemy_safe(self.owner,o):continue
                key=('safe',id(o));remaining=max((left for p,left in self.points if objective_area_contains(p,18,o)),default=0.)
                if remaining>0:
                    value=self.ticks.get(key,0)+min(dt,remaining)
                    if value>=1-1e-7:area_objective(self.owner,o,720);value-=1
                    self.ticks[key]=max(0.,value)
                else:self.ticks.pop(key,None)
            self.points=[(p,left-dt) for p,left in self.points if left-dt>1e-7]
        return self.pending>0 or bool(self.points)
    def draw(self):
        for p,_ in self.points:screen.blit(fire_sprite(pygame.time.get_ticks()//90%4),(int(p.x)-22,int(p.y)-25))
@lru_cache(maxsize=4)
@cache_render_asset134
def fire_sprite(frame):
    surf=pygame.Surface((44,44),pygame.SRCALPHA)
    draw134.ellipse(surf,(213,69,19,190),(2,17,40,24))
    for i,x in enumerate((9,20,31)):
        h=15+(frame+i*2)%4*3;draw134.polygon(surf,(255,136,28),[(x-7,32),(x,32-h),(x+7,32)])
        draw134.polygon(surf,(255,229,99),[(x-3,30),(x+1,35-h//2),(x+4,30)])
    return surf
def bo_arrow(owner,angle,damage,radius):
    shot=Projectile(owner,owner.pos,angle,279.9,damage,(255,195,65),7,max_range=owner.attack_range);shot.explosion_radius=radius;return shot
class GhostAttack:
    def __init__(self,owner):self.owner=owner;self.start=owner.pos.copy();self.end=self.start.copy();self.delay=1.
ghosts=[]
def tick_ghosts(fighters,bears,dt):
    for ghost in ghosts[:]:
        ghost.delay-=dt
        if ghost.delay>0:continue
        ghosts.remove(ghost);owner=ghost.owner
        if not owner.alive:continue
        for e in fighters+bears:
            if e.alive and e.team!=owner.team and segment_dist(e.pos,ghost.start,ghost.end)<=30+e.radius:
                if e.hurt(1000,owner)>0:normal_charge(owner,20.025)
        melee_objectives(owner,ghost.start,ghost.end,30,1000)
        add_effect(ghost.end,35,PURPLE,.35,4);ghost_visuals.append((ghost.start,ghost.end,pygame.time.get_ticks()+260))
ghost_visuals=[]
def draw_ghosts():
    now=pygame.time.get_ticks();ghost_visuals[:]=[g for g in ghost_visuals if g[2]>now]
    for a,b,end in ghost_visuals:
        p=a.lerp(b,clamp(1-(end-now)/260,0,1));screen.blit(character_sprite('모티스',1 if b.x>=a.x else -1,0,False,True),(int(p.x)-32,int(p.y)-43))
        smooth_draw132.line(screen,PURPLE,a,b,3)

# ===== src/components/shields.py =====
def hyper_heal(source,target,amount,enabled):
    if is_shadow(target):return 0.
    excess=max(0.,amount-max(0.,target.max_hp-target.hp));actual=poco_heal(source,target,amount)
    if enabled and excess>0:
        if excess>=getattr(target,'extra_shield',0.):target._shield_source126=source
        target.extra_shield=max(getattr(target,'extra_shield',0.),excess);target.extra_shield_time=5.;target.extra_shield_rate=target.extra_shield/5
        add_popup(target.pos,'+'+str(int(excess))+' 보호막',PURPLE)
    return actual
def tick_shield(f,dt):
    if f.extra_shield_time>0:
        f.extra_shield_time=max(0,f.extra_shield_time-dt);f.extra_shield=max(0,f.extra_shield-f.extra_shield_rate*dt)
        if f.extra_shield_time<=0:f.extra_shield=0.
def absorb_shield(f,damage):
    absorbed=min(damage,f.extra_shield);f.extra_shield-=absorbed
    source=getattr(f,'_shield_source126',None)
    return damage-absorbed
@lru_cache(maxsize=256)
def scaled_bear(frame,flash,attack,heading,paw,large):
    img=bear_sprite(frame,flash,attack,heading,paw)
    return pygame.transform.smoothscale(img,(round(img.get_width()*1.25),round(img.get_height()*1.25))) if large else img

# ===== src/ui/settings.py =====
FPS_OPTIONS=(60,120,144,240)
ZOOM_OPTIONS=(1.0,1.15,1.25,1.4,1.55)
BATTLE_FPS=settings.get('fps',120)
if BATTLE_FPS not in FPS_OPTIONS:BATTLE_FPS=120
camera_zoom=settings.get('zoom',1.25)
if camera_zoom not in ZOOM_OPTIONS:camera_zoom=1.25
graphics_level=settings.get('graphics',1)
if graphics_level not in (0,1,2):graphics_level=1
settings.pop('output_level131',None)  # ignore obsolete resolution preference
diagnostics=bool(settings.get('diagnostics',False))
ROLES={'셸리':'대미지 딜러','니타':'대미지 딜러','보':'컨트롤러','모티스':'어쌔신','엘 프리모':'탱커','포코':'서포터'}
def toggle_diagnostics():
    global diagnostics
    diagnostics=not diagnostics;settings['diagnostics']=diagnostics;save_profile()
def follow_camera(player,dt):
    world_w,world_h=world_surface.get_size()
    if not camera_enabled:return pygame.Rect(0,0,world_w,world_h)
    w,h=min(world_w,round(WIDTH/camera_zoom)),min(world_h,round(HEIGHT/camera_zoom))
    ahead=getattr(player,"_actual_vel68",pygame.Vector2())*.22
    target=pygame.Vector2(clamp(player.pos.x+ahead.x-w/2,0,world_w-w),clamp(player.pos.y+ahead.y-h/2,0,world_h-h))
    old=pygame.Vector2(camera_rect.topleft)
    if camera_rect.size!=(w,h):old=target
    pos=old.lerp(target,1-math.exp(-9*dt))
    if graphics_level and pygame.time.get_ticks()<shake_until:
        now=pygame.time.get_ticks();strength=min(4.,(shake_until-now)/45.)
        pos+=pygame.Vector2(math.sin(now*.081)*strength,math.cos(now*.107)*strength)
    return pygame.Rect(round(clamp(pos.x,0,world_w-w)),round(clamp(pos.y,0,world_h-h)),w,h)
# Retain the old single map as slot 1; additional maps are separate files.
slot_names=settings.get('map_names',[])
if not isinstance(slot_names,list):slot_names=[]
slot_names=[str(n)[:20] for n in slot_names[:8]]
slot_names += [f'맵 {i+1}' for i in range(len(slot_names),8)]
map_slot=settings.get('map_slot',0)
if not isinstance(map_slot,int) or not 0<=map_slot<8:map_slot=0

# ===== src/save/map_slots.py =====
def slot_path(i):return PROFILE.with_name('arena_brawlers_map.json' if i==0 else f'arena_brawlers_map_{i+1}.json')
def select_map_slot(i,persist=True):
    global map_slot,MAP_FILE,custom_map,custom_map_saved,map_choice
    map_slot=i;MAP_FILE=slot_path(i);custom_map=[];custom_map_saved=False
    try:
        raw=ProfileStore.read(MAP_FILE, list)
        if not isinstance(raw,list):raise ValueError('invalid map')
        custom_map=[(int(x),int(y),k) for x,y,k in raw if 1<=int(x)<=29 and 1<=int(y)<=18 and k in ('wall','bush','water','steel','spawn_blue','spawn_red')]
        custom_map_saved=True
    except (OSError,ValueError,TypeError):pass
    if persist:map_choice='사용자 맵' if custom_map_saved else '랜덤'
    elif not custom_map_saved and map_choice=='사용자 맵':map_choice='랜덤'
    settings['map_slot']=i
    if persist:save_profile()
select_map_slot(map_slot,False)
def manage_map_slots():
    global custom_map,custom_map_saved,map_choice
    pygame.key.start_text_input();name=slot_names[map_slot];confirm=False;message=''
    try:
        while True:
            clock.tick(60);screen.blit(ui_background('blue'),(0,0));ui_label('사용자 맵 관리',500,55,WHITE,UI_TITLE)
            ui_text(f'슬롯 {map_slot+1}/8 · '+('저장됨' if custom_map_saved else '빈 슬롯'),500,160,WHITE,FONT,True)
            hud_panel((150,220,700,70));ui_text(name or '맵 이름 입력',500,255,WHITE,FONT,True)
            ui_text('이름 입력 · ENTER 저장 · ESC 돌아가기',500,330,WHITE,FONT,True)
            ui_text('F8 삭제 확인'+(' (한 번 더 누르면 삭제)' if confirm else ''),500,380,RED,FONT,True)
            ui_text(message,500,440,YELLOW,SMALL,True);present()
            for e in pygame.event.get():
                if e.type==pygame.QUIT:save_profile();pygame.quit();sys.exit()
                if e.type==pygame.TEXTINPUT:name=(name+e.text)[:20];confirm=False
                if e.type==pygame.KEYDOWN:
                    if e.key==pygame.K_ESCAPE:return
                    if e.key==pygame.K_F11:toggle_fullscreen()
                    if e.key==pygame.K_BACKSPACE:name=name[:-1];confirm=False
                    if e.key==pygame.K_RETURN:
                        slot_names[map_slot]=name.strip() or f'맵 {map_slot+1}';settings['map_names']=slot_names;save_profile();return
                    if e.key==pygame.K_F8:
                        if confirm:
                            try:
                                MAP_FILE.with_name(MAP_FILE.name + '.bak').unlink(missing_ok=True)
                                MAP_FILE.unlink(missing_ok=True)
                            except OSError:message='파일 삭제 실패';confirm=False;continue
                            custom_map=[];custom_map_saved=False;map_choice='랜덤';save_profile();return
                        confirm=True
    finally:pygame.key.stop_text_input()

# ===== src/ui/map_preview.py =====
@lru_cache(maxsize=48)
def map_preview(mode,choice,cells):
    surf=pygame.Surface((70,48));surf.fill((72,145,83))
    # Preview a representative base map for random mode, without consuming RNG.
    tiles=[(x+14,y+20,k) for x,y,k in cells] if choice=='사용자 맵' and mode in SHOWDOWN_MODES else cells if choice=='사용자 맵' else map_cells(mode,choice if choice in MAP_PACK120 else '기본')
    colors={'wall':(205,151,89),'steel':(160,176,193),'bush':(35,108,50),'water':(65,163,222),'spawn_blue':(80,190,255),'spawn_red':(255,90,110)}
    for x,y,k in tiles:draw134.rect(surf,colors[k],(int(x*70/MAP_SIZES.get(mode,(31,20))[0]),int(y*48/MAP_SIZES.get(mode,(31,20))[1]),max(1,70//MAP_SIZES.get(mode,(31,20))[0]),max(1,48//MAP_SIZES.get(mode,(31,20))[1])))
    draw134.rect(surf,(225,214,170),surf.get_rect(),1);return surf
# More legible status effects. All animations use wall-clock time; combat stays dt-based.
# Prioritize reachable cubes and boxes in showdown, but never ignore a nearby threat.

# ===== src/ai/resources.py =====
def ai_resource_collection(bot,fighters,bears,dt,obstacles,shots):
    if not bot.alive or bot.stun_timer or bot.jump_timer or bot.knockback_timer or getattr(bot,'mortis_left',0):return ai_poco(bot,fighters,bears,dt,obstacles,shots)
    if active_mode in ('쇼다운','듀오 쇼다운') and bot.hp>bot.max_hp*.55:
        enemy=get_target(bot,fighters,bears)
        danger=enemy is not None and bot.pos.distance_squared_to(enemy.pos)<max(180,bot.attack_range)**2
        if not danger:
            cube=min((c for c in active_cubes if c.alive),key=lambda c:bot.pos.distance_squared_to(c.pos),default=None)
            if cube and bot.pos.distance_squared_to(cube.pos)<300**2:
                bot_move_toward(bot,cube.pos,dt,obstacles);return
            box=min((o for o in active_objectives if o.get('hp',0)>0 and o.get('team')==-1),key=lambda o:bot.pos.distance_squared_to(o['pos']),default=None)
            if box and bot.pos.distance_squared_to(box['pos'])<270**2:
                if normal_attack_ready(bot) and distance(bot.pos,box['pos'])<bot.attack_range+box['r']*.5 and not wall_blocks(bot.pos,box['pos'],obstacles):bot.attack(box['pos'],shots,fighters,bears)
                else:bot_move_toward(bot,box['pos'],dt,obstacles)
                return
    return ai_poco(bot,fighters,bears,dt,obstacles,shots)
# Record matches and present per-team scores; training does not change the record.

# ===== src/save/rewards.py =====
def match_won(p,result):
    if '무승부' in result or '패배' in result:return False
    if '승리' in result:
        if '레드' in result:return p.team==1
        if '블루' in result:return p.team==0
    return '승리' in result or '우승' in result

def apply_match_reward(p,result):
    if active_mode in ('연습장',*PVE_MODES) or getattr(p,'practice71',False):return
    data=profile['brawlers'][p.name];data['matches']=int(data.get('matches',0))+1
    won=match_won(p,result)
    data['wins']=int(data.get('wins',0))+int(won)
    delta=0 if '무승부' in result else 8 if won else -3
    data['trophies']=max(0,data['trophies']+delta);profile['trophies']=profile['legacy_trophies']+sum(x['trophies'] for x in profile['brawlers'].values());profile['coins']+=10;profile['points']+=5
def record_text(name):
    d=profile['brawlers'][name];m=d.get('matches',0);w=d.get('wins',0)
    return f'{m}전 {w}승 · 승률 {100*w/m:.0f}%' if m else '전적 기록 없음'
# Static terrain is composited only when the obstacle list changes.

# ===== src/graphics/terrain.py =====
storm_state={'rings':0,'rank':None}
def static_terrain(obstacles,mode):
    global screen
    key=('render_layer',mode,CURRENT_THEME82)
    layer=obstacles._index.get(key) if isinstance(obstacles,ObstacleList) else None
    if layer is not None:return layer
    layer=field_surface.copy();original=screen
    try:
        screen=layer
        if mode == "브롤 볼":
            smooth_draw132.line(screen, WHITE, (ARENA.centerx, ARENA.top), (ARENA.centerx, ARENA.bottom), 2 )
            smooth_draw132.circle(screen, WHITE, ARENA.center, 65, 2 )
            smooth_draw132.rect(screen, WHITE, (ARENA.left - 12, 270, 16, 180), 3 )
            smooth_draw132.rect(screen, WHITE, (ARENA.right - 4, 270, 16, 180), 3 )
            smooth_draw132.rect(screen, (100, 175, 255), (ARENA.left + 8, 305, 28, 90), 2 )
            smooth_draw132.rect(screen, (255, 110, 110), (ARENA.right - 36, 305, 28, 90), 2 )
        if mode=="바스켓 브롤":BasketBall.draw_static_court()
        for o in obstacles:o.draw()
    finally:screen=original
    if isinstance(obstacles,ObstacleList):obstacles._index[key]=layer
    return layer
def draw_water_glint(o):
    x,y=o.rect.topleft;phase=(pygame.time.get_ticks()//85+x//10)%20
    smooth_draw132.line(screen,(126,214,241),(x+4+phase,y+19),(x+9+phase,y+19),2)

# ===== src/brawlers/barley_piper_support.py =====
GADGETS.update({'발리':[('끈적한 시럽 칵테일','발밑에 4초간 둔화 장판 (반경 2.5타일, 이동 -50%)'),('약초 칵테일','1초 후 자신과 주변 아군 발밑에 5초간 매초 810 회복')], '파이퍼':[('자동 조준기','6타일 이내 가장 가까운 적에게 180 고정 피해 및 넉백'),('가정용 레시피','다음 평타 유도탄, 최대 이동 거리 12.3타일')]})
STAR_NAMES.update({'발리':('메디컬 알코올','유독성 알코올'),'파이퍼':('매복','재빠른 저격')})
STAR_DESCRIPTIONS.update({'발리':('평타 사용 즉시 HP 540 회복','평타 장판 1틱당 피해 +200'), '파이퍼':('덤불에서 일반 공격을 발사하면 거리에 따라 추가 피해 252~1,260 (최대 사거리 +1,260)','평타 명중 시 탄약 0.4발 즉시 회복')})
ROLES.update({'발리':'투척수','파이퍼':'저격수'})
NEW_BRAWLERS=('발리','파이퍼')
current_new_shots=[]  # reference to the current battle's projectile list
def hyper_duration(f):
    name=f if isinstance(f,str) else f.name
    return 5. if name in (*NEW_BRAWLERS,'미나','스타 노바','시리우스','더그') else 7.
def bounded_point(p,margin=1):
    return pygame.Vector2(clamp(p.x,ARENA.left+margin,ARENA.right-margin),clamp(p.y,ARENA.top+margin,ARENA.bottom-margin))
def aimed_point(f,target,reach):
    delta=pygame.Vector2(target)-f.pos
    if delta.length_squared()>reach*reach:delta.scale_to_length(reach)
    return bounded_point(f.pos+delta)
def barley_pattern(f,target,ultimate=False,boost=False):
    center=aimed_point(f,target,279.9 if ultimate else 219.9)
    if not ultimate:return [center]
    spread=max(8.,distance(f.pos,center)*.24)
    if boost:
        # Three large bottles at the vertices of an equilateral triangle.
        # Keep the vertex radius smaller than the field radius so the three
        # puddles overlap and the middle has no empty hole.
        forward=direction(f.pos,center)
        if forward.length_squared()==0:forward=pygame.Vector2(1,0)
        base_radius=min(max(34.,spread*.68),72.)
        angles=(-90,30,150)
        return [bounded_point(center+forward.rotate(a)*base_radius) for a in angles]
    return [center]+[bounded_point(center+pygame.Vector2(x*spread,y*spread)) for x,y in ((-1,-1),(1,-1),(-1,1),(1,1))]
def area_contains(p,r,target,extra=0):
    return p.distance_squared_to(target)<=(r+extra)**2
def destroy_area(pos,r,obstacles,bush_only=False):
    dead=[]
    for o in obstacles:
        if not o.bush and (bush_only or o.kind!='wall'):continue
        q=pygame.Vector2(clamp(pos.x,o.rect.left,o.rect.right),clamp(pos.y,o.rect.top,o.rect.bottom))
        if pos.distance_squared_to(q)<=r*r:dead.append(o)
    if dead:
        gone=set(map(id,dead));obstacles[:]=[o for o in obstacles if id(o) not in gone]
        for o in dead:debris(o.rect.center)
def area_objective(owner,o,damage):
    if o.get('hp',0)<=0 or o.get('team')==owner.team:return False
    hp=o['hp'];damage_objective(o,damage*attack_scale(owner))
    if hp>0 and o['hp']<=0 and o.get('team')==-1:
        active_cubes.append(PowerCube(o['pos']));debris(o['pos'])
    return o['hp']<hp
@lru_cache(maxsize=32)
@cache_render_asset134
def puddle_sprite(radius,kind):
    size=radius*2+6;s=pygame.Surface((size,size),pygame.SRCALPHA);p=(radius+3,radius+3)
    fill,edge={'normal':((141,219,48,95),(194,244,69,200)), 'super':((244,103,32,105),(255,195,55,210)), 'hyper':((173,63,229,115),(228,147,255,220)), 'heal':((49,226,111,90),(132,255,164,220)), 'syrup':((122,53,164,115),(220,128,239,205))}[kind]
    draw134.circle(s,fill,p,radius);draw134.circle(s,edge,p,radius,2)
    for dx,dy in ((-.42,-.2),(.35,.3),(.1,-.47)):
        x,y=int(p[0]+radius*dx),int(p[1]+radius*dy)
        if kind=='heal':
            draw134.line(s,edge,(x-5,y),(x+5,y),3);draw134.line(s,edge,(x,y-5),(x,y+5),3)
        else:draw134.circle(s,edge,(x,y),max(2,radius//13),2)
    return s
class BottleField:
    # One cast, multiple independent flight times. The same tick can hit a
    # target only once, even when more than one puddle overlaps.
    def __init__(self,owner,centers,kind,damage=0,charge=0,radius=60,speed=174.9,ticks=2,duration=1.9,delay=None):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.vel=pygame.Vector2();self.radius=radius;self.damage=damage;self.charge=charge
        self.kind=kind;self.ticks=ticks;self.duration=duration;self.age=0.;self.hit=[set() for _ in range(ticks)]
        self.bottles=[]
        for p in centers:
            p=pygame.Vector2(p);arrival=delay if delay is not None else distance(self.pos,p)/speed
            self.bottles.append([p,arrival,0,False])
        self.life=max(b[1] for b in self.bottles)+duration
    def update(self,dt,obstacles,fighters,bears):
        self.age+=dt;self.life=max(0.,self.life-dt)
        for b in self.bottles:
            p,arrival,index,landed=b
            t=self.age-arrival
            if t< -1e-8:continue
            if not landed:
                b[3]=True;add_effect(p,self.radius,(195,130,255) if self.kind=='hyper' else (120,237,100) if self.kind=='heal' else (248,190,75),.25,2)
                if self.kind=='hyper':destroy_area(p,self.radius,obstacles,True)
            while index<self.ticks and t+1e-8>=index:
                seen=self.hit[index]
                targets=fighters if self.kind=='heal' else fighters+bears
                for e in targets:
                    if not e.alive or e in seen or not area_contains(p,self.radius,e.pos,e.radius):continue
                    if self.kind=='heal':
                        if e.team!=self.team or getattr(e,'jump_timer',0)>0:continue
                        seen.add(e);poco_heal(self.owner,e,810)
                    elif e.team!=self.team:
                        seen.add(e)
                        if e.hurt(self.damage,self.owner)>0:
                            if self.kind=='normal':normal_charge(self.owner,self.charge)
                            else:self.owner.charge_super(self.charge)
                if self.kind in ('normal','super','hyper'):
                    for o in active_objectives:
                        key=('objective',id(o))
                        if key not in seen and o.get('hp',0)>0 and o.get('team')!=self.team and objective_area_contains(p,self.radius,o):
                            seen.add(key);area_objective(self.owner,o,self.damage)
                    for totem in current_totems:
                        if totem.alive and totem.team!=self.team and totem not in seen and area_contains(p,self.radius,totem.pos,totem.radius):
                            seen.add(totem);totem.hurt(self.damage,self.owner)
                index+=1
            b[2]=index
        return self.life>1e-8
    def draw(self):
        for p,arrival,index,landed in self.bottles:
            t=self.age-arrival
            if t<0:
                u=clamp(self.age/max(.001,arrival),0,1);ground=self.pos.lerp(p,u);air=ground+pygame.Vector2(0,-math.sin(math.pi*u)*70)
                smooth_draw132.ellipse(screen,(38,63,48),(ground.x-8,ground.y-3,16,6))
                d=pygame.Vector2(1,0).rotate(u*540);c=(141,249,142) if self.kind=='heal' else (190,110,245) if self.kind=='hyper' else (245,191,75)
                smooth_draw132.line(screen,(42,36,48),air-d*10,air+d*9,13);smooth_draw132.line(screen,c,air-d*8,air+d*5,9);smooth_draw132.line(screen,(255,247,188),air-d*4,air+d*3,3);smooth_draw132.circle(screen,(242,230,180),air+d*9,4)
            elif t<self.duration:
                sprite=puddle_sprite(round(self.radius),self.kind);screen.blit(sprite,sprite.get_rect(center=(round(p.x),round(p.y))))
                if graphics_level and t<.35:CombatVisuals.splash(p,self.radius,self.kind,t/.35)
def syrup_factor(f):
    if not current_new_shots or getattr(f,'jump_timer',0)>0:return 1.
    for shot in syrup_cache:
        if isinstance(shot,BottleField) and shot.kind=='syrup' and shot.team!=f.team and shot.life>0 and area_contains(shot.bottles[0][0],shot.radius,f.pos):return 1. if poco_immune(f) else .5
    return 1.
def piper_stats(travel,base=3600,ambush=False,boost=False):
    ratio=clamp(travel/300.,0.,1.)
    distance_factor=.2+.8*ratio
    damage=base*distance_factor*(1.05 if boost else 1)+(1260*distance_factor if ambush else 0)
    return damage,8.225+33.*ratio
def piper_reload(f,amount=.4):
    if f.ammo>=3:return
    period=RELOAD['파이퍼'];f.reload_timer+=period*amount
    while f.reload_timer>=period-1e-9 and f.ammo<3:
        f.reload_timer=max(0.,f.reload_timer-period);f.ammo+=1
    if f.ammo>=3:f.reload_timer=0.
def push_enemy(owner,e,origin,reach):
    if getattr(e,'invulnerable_timer',0)>0 or getattr(e,'jump_timer',0)>0 or getattr(e,'jump_landing_pending',False) or poco_immune(e):return
    if hasattr(e,'knockback_timer'):
        e.knockback_vector=direction(origin,e.pos);e.knockback_speed=420;e.knockback_timer=reach/420
        drop_knocked_ball(e)
class PiperBullet:
    def __init__(self,owner,target,homing=False,gadget=False):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.vel=direction(self.pos,target)*399.9
        self.speed_value=399.9;self.radius=10;self.travel=0.;self.homing=homing;self.gadget=gadget;self.limit=369. if homing else 180. if gadget else 300.
        self.life=self.limit/self.speed_value;self.damage=180 if gadget else owner.damage*gear_damage(owner);self.boost=hyper_on(owner)
        self.ambush=not gadget and owner.star==0 and any(o.bush and o.rect.collidepoint(owner.pos) for o in current_obstacles)
        self.refund=not gadget and owner.star==1;self.lock=None
    def update(self,dt,obstacles,fighters,bears):
        enemies=[e for e in fighters+bears if e.alive and e.team!=self.team]
        if self.homing:
            if self.lock not in enemies or not visible_to(self.owner,self.lock):self.lock=None
            if self.lock is None:
                forward=self.vel.normalize()
                candidates=[e for e in enemies if visible_to(self.owner,e) and distance(self.pos,e.pos)<=210 and (e.pos-self.pos).dot(forward)>0 and abs(forward.angle_to(direction(self.pos,e.pos)))<=65]
                if candidates:self.lock=min(candidates,key=lambda e:distance(self.pos,e.pos))
            if self.lock is not None:
                angle=self.vel.angle_to(direction(self.pos,self.lock.pos));angle=(angle+180)%360-180
                self.vel=self.vel.rotate(clamp(angle,-210*dt,210*dt))
        barriers=active_windmills(fighters) if not self.gadget else ()
        length=min(self.limit-self.travel,self.speed_value*dt)
        if length<=1e-8:return False
        a=self.pos.copy();end=a+self.vel.normalize()*length
        wall_t,wall=first_wall_hit(a,end,self.radius,obstacles)
        barrier_t=windmill_entry(self.team,a,end,self.radius,barriers) if barriers else None
        barrier=barrier_t is not None and (wall_t is None or barrier_t<wall_t)
        limit=barrier_t if barrier else wall_t if wall_t is not None else 1.
        enemies=[e for e in enemies if not getattr(e,'jump_timer',0) and not getattr(e,'jump_landing_pending',False)]
        hits=projectile_contacts(self,a,end,enemies,active_objectives,limit,barrier or wall is not None)
        if hits:limit,kind,e=hits[0]
        self.pos=a.lerp(end,limit);self.travel+=length*limit;self.life=max(0.,(self.limit-self.travel)/self.speed_value)
        if hits:
            damage,charge=(180,0) if self.gadget else piper_stats(self.travel,self.damage,self.ambush,self.boost)
            if kind==1:area_objective(self.owner,e,damage)
            elif kind==2:e.hurt(damage,self.owner)
            elif getattr(e,'deflect',0)>0:e.charge_super(5)
            elif e.hurt(damage,self.owner)>0:
                if self.gadget:push_enemy(self.owner,e,self.pos-self.vel.normalize()*10,60)
                else:
                    normal_charge(self.owner,charge)
                    if self.refund and self.owner.alive:piper_reload(self.owner)
            return False
        if barrier:add_effect(self.pos,18,(147,246,230),.18,2);return False
        if wall is not None or not ARENA.collidepoint(self.pos):return False
        return self.life>1e-8
    def draw(self):
        d=self.vel.normalize();c=(137,250,150) if self.homing or self.gadget else (255,212,62) if self.ambush else (194,111,255) if self.boost else (250,226,184)
        CombatVisuals.comet(self.pos,d,c,46,6)
        smooth_draw132.circle(screen,(255,251,235),self.pos,3)
class PiperGrenade:
    def __init__(self,owner,pos,delay,boost):
        self.owner=owner;self.team=owner.team;self.pos=bounded_point(pos);self.vel=pygame.Vector2();self.radius=60;self.life=delay;self.damage=1800*(1.05 if boost else 1)*gear_damage(owner);self.boost=boost
    def update(self,dt,obstacles,fighters,bears):
        self.life-=dt
        if self.life>1e-8:return True
        destroy_area(self.pos,self.radius,obstacles)
        add_effect(self.pos,self.radius,PURPLE if self.boost else (255,164,65),.45,5)
        for e in fighters+bears:
            if e.alive and e.team!=self.team and area_contains(self.pos,self.radius,e.pos,e.radius) and e.hurt(self.damage,self.owner)>0:self.owner.charge_super(20.25)
        for o in active_objectives:
            if objective_area_contains(self.pos,self.radius,o):area_objective(self.owner,o,self.damage)
        damage_devices_area(self.owner,self.pos,self.radius,self.damage)
        return False
    def draw(self):
        p=self.pos;c=PURPLE if self.boost else (251,179,64)
        smooth_draw132.circle(screen,c,p,self.radius,1);smooth_draw132.circle(screen,(44,36,42),p,10);smooth_draw132.circle(screen,c,p,7);smooth_draw132.rect(screen,(220,222,224),(p.x-3,p.y-13,6,5),border_radius=2)
def ai_ranged_specialists(bot,fighters,bears,dt,obstacles,shots):
    if bot.name not in NEW_BRAWLERS:return ai_resource_collection(bot,fighters,bears,dt,obstacles,shots)
    if not bot.alive or bot.stun_timer or bot.jump_timer or bot.knockback_timer:return
    enemy=get_target(bot,fighters,bears);d=distance(bot.pos,enemy.pos) if enemy else 1e6
    if bot.name=='발리' and bot.gadget_choice==1 and any(a.alive and a.team==bot.team and a.hp<a.max_hp*.65 and distance(bot.pos,a.pos)<=180 for a in fighters):bot.use_gadget(bot.pos,bears,fighters)
    if not enemy or d>bot.attack_range+60:
        if active_mode in ('쇼다운','듀오 쇼다운'):
            cube=min((c for c in active_cubes if c.alive),key=lambda c:distance(bot.pos,c.pos),default=None)
            if cube and distance(bot.pos,cube.pos)<300:bot_move_toward(bot,cube.pos,dt,obstacles);return
            box=min((o for o in active_objectives if o.get('team')==-1 and o.get('hp',0)>0),key=lambda o:distance(bot.pos,o['pos']),default=None)
            if box and distance(bot.pos,box['pos'])<330:
                if distance(bot.pos,box['pos'])<=bot.attack_range and (bot.name=='발리' or not wall_blocks(bot.pos,box['pos'],obstacles)):bot.attack(box['pos'],shots,fighters,bears)
                else:bot_move_toward(bot,box['pos'],dt,obstacles)
                return
    if not enemy:return ai_resource_collection(bot,fighters,bears,dt,obstacles,shots)
    clear=not wall_blocks(bot.pos,enemy.pos,obstacles)
    if bot.name=='발리':
        aim=lead68(bot,enemy)
        if bot.gadget_choice==0 and d<95:bot.use_gadget(bot.pos,bears,fighters)
        if bot.super_charge>=100 and d<279.9:bot.use_super(aim,shots,fighters,bears)
        if d<105 or bot.hp<bot.max_hp*.3:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*120,dt,obstacles)
        elif d>205:bot_move_toward(bot,enemy.pos,dt,obstacles)
        if d<260 and random.random()<dt*(.85,5,40)[difficulty]:bot.attack(aim,shots,fighters,bears)
    else:
        away=bot.pos+direction(enemy.pos,bot.pos)*240
        if bot.super_charge>=100 and d<105:
            bot.use_super(away,shots,fighters,bears)
            if bot.super_charge<100 or bot.jump_timer>0:return
        if (bot.gadget_choice==0 and d<=180 and clear) or (bot.gadget_choice==1 and clear and 220<d<360):bot.use_gadget(enemy.pos,bears,fighters)
        reach=369 if getattr(bot,'piper_homing',False) else 300
        if d<200 or bot.hp<bot.max_hp*.3:bot_move_toward(bot,away,dt,obstacles)
        elif d>reach-15 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        if clear and d<reach and ammo_attack120(bot,enemy,obstacles) and random.random()<dt*(.85,5,40)[difficulty]:bot.attack(lead68(bot,enemy),shots,fighters,bears)

# ===== src/brawlers/mina_edgar_support.py =====
ROLES.update({'미나':'대미지 딜러','에드거':'어쌔신'})
GADGETS.update({'미나':[('윈드밀','시전 위치에 1초간 고정된 바람 장벽, 기존 반경 대비 50% 증가. 지정된 적 발사체 차단'),('카포어랍쇼?','다음 궁극기 명중 시 궁극기 즉시 재충전')], '에드거':[('플라이 하이','6.67타일 목도리 발사, 브롤러 또는 벽에 닿으면 도약'),('하드코어','보호막 3,700, 7초에 걸쳐 감소')]})
STAR_NAMES.update({'미나':('줌 줌 줌','꼼짝 마'),'에드거':('하드 랜딩','주먹다짐')})
STAR_DESCRIPTIONS.update({'미나':('3타 명중 시 실제 피해의 50% 회복','궁극기에 맞은 적이 착지하면 1.5초 속박'), '에드거':('궁극기/플라이 하이 착지: 반경 3타일 1,490, 직접 명중 2,980','일반 공격 흡혈 효과 30% 증가 (35% → 45.5%)')})
BUFFIES['에드거']=('붙잡기 성공 시 2.5초간 이동 속도 +25%','1초간 군중 제어 면역','착지 공격 명중당 궁극기 25% 충전','적 브롤러 처치 시 최대 HP 20% 회복')
MINA_RANGES=(240.,180.,140.1);MINA_WIDTHS=(8.,15.,0.)
MINA_DAMAGE=(1600.,2000.,3600.);MINA_CHARGE=(14.4,18.,36.)
NEW63=('미나','에드거');syrup_cache=[]
def refresh_syrup_cache(shots):
    syrup_cache[:]=[s for s in shots if isinstance(s,BottleField) and s.kind=='syrup' and s.life>0]
def reset_new_state(f):
    reset_spark_state(f)
    f._damian_stun_wall127=False;f._damian_bounce128=False;f._damian_ring_air127=0.;f._damage_popup128=None
    reset_127(f)
    f.doug_buff=0
    f.float_status=FloatStatus()
    reset_gear_state(f)
    f.lift_timer=0.;f.lift_end=None;f.lift_root=False;f.root_timer=0.;f.windmill=0.;f.windmill_pos=None;f.mina_ready=False;f.mina_stage=0;f.mina_combo=0.;f.mina_pending=None;f.mina_dash_left=0.;f.mina_dash_dir=pygame.Vector2();f.edgar_speed_timer=0.;f.edgar_gadget_speed=0.;f.edgar_cc=0.;f.edgar_rage_flag=False;f.edgar_jump_kind=None;f.edgar_grapple=False;f.edgar_jump_boost=False;f.edgar_reload_factor=1.
    if hasattr(f,"edgar_punches"):f.edgar_punches.clear()
    if f.name=='미나':f.attack_range=240.
    elif f.name=='메그':reset_meg(f)
    elif f.name=='스타 노바':reset_star_nova(f);f.speed=85.5;f.attack_range=170.1
def edgar_rage(f):return getattr(f,'edgar_rage_flag',False) and hyper_on(f)
def edgar_speed(f):return max(1.,1.24 if getattr(f,'edgar_speed_timer',0)>0 else 1.,1.25 if getattr(f,'edgar_gadget_speed',0)>0 else 1.)
def cc_immune63(f):return is_floating(f) or getattr(f,'edgar_cc',0)>0 or poco_immune(f)
def blocked63(f):return fear_active(f) or is_floating(f) or not f.alive or f.jump_timer>0 or f.jump_landing_pending or f.stun_timer>0 or f.silence_timer>0 or getattr(f,'lift_timer',0)>0
def nearby_landing(f,target,reach,obstacles):
    # Deterministic local search; never teleport to a distant random tile.
    origin=f.pos;end=bounded_point(aimed_point(f,target,reach),f.radius+1)
    if valid_position(end,movement_radius(f),obstacles):return end
    for r in (6,12,18,24,30,42,54,72,90):
        for i in range(16):
            q=bounded_point(end+pygame.Vector2(r,0).rotate(i*22.5),f.radius+1)
            if q.distance_squared_to(origin)<=(reach+.01)**2 and valid_position(q,movement_radius(f),obstacles):return q
    return None
def wall_normal63(p,wall,heading):
    r=wall.rect;q=pygame.Vector2(clamp(p.x,r.left,r.right),clamp(p.y,r.top,r.bottom));n=p-q
    if n.length_squared()>1e-8:return n.normalize()
    return min(((abs(p.x-r.left),pygame.Vector2(-1,0)),(abs(p.x-r.right),pygame.Vector2(1,0)),(abs(p.y-r.top),pygame.Vector2(0,-1)),(abs(p.y-r.bottom),pygame.Vector2(0,1))),key=lambda x:x[0])[1]
def mina_ray_hit(a,b,radius,obstacles):
    """First physical wall or arena-edge hit; normal points into free space."""
    t,wall=first_wall_hit(a,b,radius,obstacles)
    normal=wall_normal63(a+(b-a)*t,wall,b-a) if wall is not None else None
    dx,dy=b.x-a.x,b.y-a.y
    # The outer wall is not stored in the obstacle list. Sweep against the
    # inset boundary so the wide hurricane touches it with its outer edge.
    rx=min(radius,ARENA.width*.5-.1);ry=min(radius,ARENA.height*.5-.1)
    edges=[]
    if dx< -1e-9:edges.append(((ARENA.left+rx-a.x)/dx,pygame.Vector2(1,0)))
    elif dx>1e-9:edges.append(((ARENA.right-rx-a.x)/dx,pygame.Vector2(-1,0)))
    if dy< -1e-9:edges.append(((ARENA.top+ry-a.y)/dy,pygame.Vector2(0,1)))
    elif dy>1e-9:edges.append(((ARENA.bottom-ry-a.y)/dy,pygame.Vector2(0,-1)))
    # A shot may start inside the inset while its owner stands near the edge.
    # Only reflect at time zero if it is travelling farther out of the arena.
    edges=[(max(0.,u),n) for u,n in edges if u<=1.+1e-9]
    if edges:
        u=min(x[0] for x in edges)
        if t is None or u<=t+1e-9:
            ns=[n for q,n in edges if abs(q-u)<1e-8]
            # A simultaneous corner collision reverses both components.
            normal=-(b-a).normalize() if len(ns)>1 else ns[0]
            t=min(1.,u)
    return t,normal

def surge_reflection_path128(origin,v,reach,obstacles):
    p=origin.copy();remaining=reach
    # No reflection count cap: each contact spends at least .08 px of range.
    while remaining>1e-7:
        end=p+v*remaining;t,n=mina_ray_hit(p,end,10.05,obstacles)
        if t is None:yield p,end;return
        q=p.lerp(end,t);yield p,q
        if n is None or v.dot(n)>=-1e-7:return
        remaining=remaining*(1-t)-.08
        p=q+n*.08;v=v.reflect(n)

def mina_reflection(p,normal,v,bounces):
    """Identical reflection and capped range extension for live rays and aiming."""
    if bounces>=MINA_REFLECT_LIMIT or v.dot(normal)>=-1e-8:return None
    bonus=max(0.,min(MINA_REFLECT_BONUS,MINA_REFLECT_BONUS_MAX-bounces*MINA_REFLECT_BONUS))
    return p+normal*.05,v.reflect(normal),bonus

def preview_reflections(origin,v,reach,radius,obstacles):
    p=origin.copy();remaining=reach
    for bounces in range(MINA_REFLECT_LIMIT+1):
        if remaining<=1e-7:break
        end=p+v*remaining;t,n=mina_ray_hit(p,end,radius,obstacles)
        if n is None:yield p,end;break
        q=p+(end-p)*t;yield p,q
        result=mina_reflection(q,n,v,bounces)
        if result is None:break
        p,v,bonus=result;remaining=remaining*(1-t)+bonus
WINDMILL_RANGE_SCALE = 1.5
def active_windmills(fighters):
    return tuple(f for f in fighters if f.alive and getattr(f,'windmill',0)>0 and f.windmill_pos is not None)
def windmill_radius(f):
    return (f.radius+12)*WINDMILL_RANGE_SCALE
def windmill_entry(team,a,b,radius,barriers):
    best=None
    for f in barriers:
        if not f.alive or f.windmill<=0 or f.team==team:continue
        c=f.windmill_pos;r=windmill_radius(f)+radius
        t=segment_circle_entry(a,b,c.x,c.y,r)
        if t is not None and (best is None or t<best):best=t
    return best
def windmill_blocks_path(team,a,b,radius,barriers):
    return windmill_entry(team,a,b,radius,barriers) is not None
def windmill_contact(shot,a,b,fighters):
    if shot.owner.name not in ('셸리','니타','보') or (shot.owner.name=='셸리' and shot.color==YELLOW):return None
    return windmill_entry(shot.team,a,b,shot.radius,active_windmills(fighters))
def draw_windmill(f):
    c=f.windmill_pos
    if c is None:return
    r=round(windmill_radius(f));phase=pygame.time.get_ticks()*.01
    smooth_draw132.circle(screen,(146,245,222),c,r,3)
    draw134.arc(screen,WHITE,(c.x-r,c.y-r,2*r,2*r),phase,phase+2.1,4)
    smooth_draw132.circle(screen,(200,255,244),c,max(6,r//5),2)
def lift_target(e,origin,reach,root):
    if not e.alive or cc_immune63(e) or getattr(e,'invulnerable_timer',0)>0 or getattr(e,'jump_timer',0)>0:return
    delta=origin-e.pos;d=delta.length();move=delta*(min(reach,d)/d) if d>1e-8 else pygame.Vector2()
    e.lift_timer=1.;e.lift_end=move_circle(e.pos,move,movement_radius(e),current_obstacles);e.lift_root=root
    if isinstance(e,Fighter):
        cancel_for_float(e)
        e.velocity5.update(0,0)
    else:
        e.knockback_timer=0.
        e.swipe_timer=0.
    add_effect(e.pos,28,(170,245,225),.28,3)
def lift_height(e):
    if getattr(e,'_damian_bounce128',False):return 22.*math.sin(math.pi*clamp(1.-e.lift_timer/.5,0.,1.))
    t=clamp(1.-getattr(e,'lift_timer',0.),0.,1.)
    u=min(1.,t/.18,(1.-t)/.25)
    return 55.*u*u*(3.-2.*u)
def draw_lift_ring(pos,height):
    x,y=pos;phase=pygame.time.get_ticks()*.012
    smooth_draw132.ellipse(screen,(34,62,67),(x-24,y+3,48,14))
    smooth_draw132.ellipse(screen,(168,242,230),(x-24,y+3,48,14),2)
    smooth_draw132.ellipse(screen,(218,255,248),(x-22,y-height+7,44,12),2)
    for i in range(3):
        a=phase+i*math.tau/3
        smooth_draw132.circle(screen,(185,246,234),(round(x+math.cos(a)*25),round(y-height+8+math.sin(a)*7)),3)
def tick_lift(e,dt):
    t=getattr(e,'lift_timer',0.)
    if t<=0:return
    if getattr(e,'_damian_bounce128',False):
        if e.lift_end is not None:e.pos=e.pos.lerp(e.lift_end,min(1.,dt/max(t,1e-8)))
        e.lift_timer=max(0.,t-dt)
        if e.lift_timer<=1e-7:
            e.lift_timer=0.;e.lift_end=None;e.lift_root=False;e._damian_bounce128=False
            e.pos=recover_actor_position(e.pos,movement_radius(e),actor_terrain127(e,current_obstacles))
        return
    if e.lift_end is not None:e.pos=move_circle(e.pos,(e.lift_end-e.pos)*min(1,dt/max(t,1e-8)),movement_radius(e),current_obstacles)
    e.lift_timer=max(0.,t-dt)
    if e.lift_timer<1e-7:
        e.lift_timer=0.;e.lift_end=None
        if e.lift_root and not cc_immune63(e):e.root_timer=max(getattr(e,'root_timer',0.),1.5)
        e.lift_root=False
class NewCombatShot:
    # Shared, swept projectile engine for both new brawlers. A cast is one object;
    # each ray has its own hit set. Only simultaneous hurricane hits are aggregated.
    def __init__(self,owner,heading,kind,damage,charge,reach,speed,radius,angles=(0,),pierce=True,reflect=False,refill=False,heal=0.,root=False):
        self.owner=owner;self.team=owner.team;self.kind=kind;self.damage=damage;self.charge=charge;self.radius=radius;self.speed=speed;self.pierce=pierce;self.reflect=reflect;self.refill=refill;self.heal=heal;self.root=root
        self.pos=owner.pos.copy();self.vel=heading*speed;self.life=reach/speed;self.boost=hyper_on(owner)
        self.rays=[dict(p=self.pos.copy(),v=heading.rotate(a),left=reach,seen=set(),bounces=0,pull=self.pos.copy()) for a in angles]
        self.color=PURPLE if self.boost else (140,231,220) if kind.startswith('mina') else (192,182,235)
    def update(self,dt,obstacles,fighters,bears):
        barriers=active_windmills(fighters)
        hits={};targets=tuple(e for e in (*fighters,*bears) if e.alive and e.team!=self.team)
        objects=tuple(o for o in active_objectives if o.get('hp',0)>0 and o.get('team')!=self.team)
        totems=tuple(t for t in current_totems if t.alive and t.team!=self.team)
        remaining=[]
        for ray in self.rays:
            budget=self.speed*dt;alive=True
            for _ in range(5):
                if budget<=1e-7 or ray['left']<=1e-7:break
                step=min(budget,ray['left'])
                a=ray['p'];v=ray['v'];end=a+v*step
                wall_t,wall=(mina_ray_hit if self.reflect else first_wall_hit)(a,end,self.radius,obstacles)
                cutoff=wall_t if wall_t is not None else 1.;events=[]
                barrier_t=windmill_entry(self.team,a,end,self.radius,barriers) if barriers else None
                blocked=barrier_t is not None and (wall_t is None or barrier_t<wall_t)
                if blocked:cutoff=barrier_t;wall=None
                for e in targets:
                    if e in ray['seen'] or getattr(e,'lift_timer',0)>0 or getattr(e,'jump_timer',0)>0 or getattr(e,'jump_landing_pending',False):continue
                    # Cheap AABB reject before exact swept circle.
                    r=self.radius+e.radius
                    if e.pos.x<min(a.x,end.x)-r or e.pos.x>max(a.x,end.x)+r or e.pos.y<min(a.y,end.y)-r or e.pos.y>max(a.y,end.y)+r:continue
                    t=segment_circle_entry(a,end,e.pos.x,e.pos.y,r)
                    if t is not None and t<=cutoff:events.append((t,0,e))
                for o in objects:
                    if id(o) in ray['seen']:continue
                    t=objective_entry(a,end,o,self.radius)
                    if t is not None and t<=cutoff:events.append((t,1,o))
                for t0 in totems:
                    if t0 in ray['seen']:continue
                    t=device_entry127(a,end,t0,self.radius)
                    if t is not None and t<=cutoff:events.append((t,2,t0))
                for t,k,e in sorted(events,key=lambda x:x[0]):
                    if k==0:
                        if getattr(e,'deflect',0)>0:
                            if getattr(e,'deflect',0)>0:e.charge_super(5)
                            alive=False;break
                        ray['seen'].add(e)
                        if self.kind=='mina_super':hits.setdefault(e,[]).append(ray['pull'].copy() if ray['bounces'] else self.owner.pos.copy())
                        else:
                            actual=e.hurt(self.damage,self.owner)
                            if actual>0:
                                normal_charge(self.owner,self.charge)
                                if self.heal and self.owner.alive:heal_fighter(self.owner,actual*self.heal,reason="lifesteal")
                    elif k==1:
                        ray['seen'].add(id(e));area_objective(self.owner,e,self.damage)
                    else:
                        ray['seen'].add(e);e.hurt(self.damage,self.owner)
                    if not self.pierce:alive=False;break
                ray['p']=a+(end-a)*cutoff;used=step*cutoff;ray['left']-=used;budget-=used
                if blocked:add_effect(ray['p'],18,(147,246,230),.18,2);alive=False
                if not alive or not ARENA.collidepoint(ray['p']):alive=False;break
                if wall is None:break
                result=mina_reflection(ray['p'],wall,v,ray['bounces']) if self.reflect else None
                if result is None:alive=False;break
                ray['pull']=ray['p'].copy();ray['p'],ray['v'],bonus=result
                ray['bounces']+=1;ray['left']+=bonus
                add_effect(ray['p'],18,self.color,.18,2)
            if alive and ray['left']>1e-7:remaining.append(ray)
        for e,origins in hits.items():
            # Hit immunity starts after applying all hurricane rays that hit in this simulation step.
            actual=e.hurt(self.damage*len(origins),self.owner)
            if actual>0:
                self.owner.charge_super(self.charge*len(origins))
                if self.refill and self.owner.alive:self.owner.super_charge=100.;self.refill=False
                if e.alive:lift_target(e,origins[0],150 if self.reflect else 36,self.root)
        self.rays=remaining
        if remaining:self.pos=remaining[0]['p'];self.vel=remaining[0]['v']*self.speed;self.life=max(r['left'] for r in remaining)/self.speed
        return bool(remaining)
    def draw(self):
        for ray in self.rays:
            p=ray['p'];v=ray['v'];side=pygame.Vector2(-v.y,v.x);c=self.color
            if self.kind=='mina_super':
                for i in range(4):
                    q=p-v*i*12;w=self.radius*(1-i*.17)
                    smooth_draw132.ellipse(screen,c,(q.x-w,q.y-w*.55,w*2,w*1.1),4)
                    draw134.arc(screen,(226,255,245),(q.x-w,q.y-w*.55,w*2,w*1.1),i*.7,i*.7+2.7,3)
                CombatVisuals.star(screen,p,8,(236,255,247))
            elif self.kind=='mina1':
                smooth_draw132.line(screen,(88,47,36),p-v*14,p+v*9,13)
                smooth_draw132.line(screen,(255,170,74),p-v*12,p+v*7,9)
                smooth_draw132.line(screen,(255,236,170),p+side*5,p-side*5,4)
            elif self.kind=='mina2':
                smooth_draw132.circle(screen,(98,53,38),p,round(self.radius)+2)
                smooth_draw132.circle(screen,(255,198,75),p,round(self.radius))
                smooth_draw132.circle(screen,(255,240,181),p,max(2,round(self.radius)-5),2)
                for i in range(6):smooth_draw132.circle(screen,(239,249,225),p+v.rotate(i*60)*self.radius*.82,3)
            else:
                # A ribbon-like scarf, with alternating folds and bright knuckles.
                pts=[p-v*i*6+side*math.sin(i*1.4)*5 for i in range(6)]
                smooth_draw132.lines(screen,(53,43,86),False,pts,15)
                smooth_draw132.lines(screen,c,False,pts,10)
                smooth_draw132.lines(screen,(245,231,255),False,pts,3)
                smooth_draw132.circle(screen,c,p,12);smooth_draw132.circle(screen,(250,239,255),p,12,2)
class MinaFan(NewCombatShot):
    def __init__(self,owner,heading,damage,heal,boost):
        super().__init__(owner,heading,'mina3',damage,36.,140.1,300.,0.,heal=heal);self.origin=owner.pos.copy();self.heading=heading;self.travel=0.;self.seen=set();self.boost=boost;self.color=PURPLE if boost else (140,231,220)
    def touches(self,p,r,old):
        delta=p-self.origin;d=delta.length()
        if d>self.travel+r or d+r<old:return False
        if d<=r:return True
        return abs((self.heading.angle_to(delta)+180)%360-180)<=32.5+math.degrees(math.asin(min(1,r/d)))
    def update(self,dt,obstacles,fighters,bears):
        barriers=active_windmills(fighters)
        old=self.travel;self.travel=min(140.1,self.travel+300*dt);self.pos=self.origin+self.heading*self.travel;self.life=(140.1-self.travel)/300
        for e in (*fighters,*bears):
            if not e.alive or e.team==self.team or e in self.seen or not self.touches(e.pos,e.radius,old) or wall_blocks(self.origin,e.pos,obstacles):continue
            self.seen.add(e)
            if barriers and windmill_blocks_path(self.team,self.origin,e.pos,0.,barriers):continue
            if getattr(e,'deflect',0)>0:e.charge_super(5);continue
            actual=e.hurt(self.damage,self.owner)
            if actual>0:
                normal_charge(self.owner,36.)
                if self.heal and self.owner.alive:heal_fighter(self.owner,actual*self.heal,reason="lifesteal")
        for o in active_objectives:
            if id(o) not in self.seen and o.get('hp',0)>0 and o.get('team')!=self.team and self.touches(o['pos'],o['r'],old) and not wall_blocks(self.origin,o['pos'],obstacles):self.seen.add(id(o));area_objective(self.owner,o,self.damage)
        for t in current_totems:
            if t.alive and t.team!=self.team and t not in self.seen and self.touches(t.pos,t.radius,old) and not wall_blocks(self.origin,t.pos,obstacles):self.seen.add(t);t.hurt(self.damage,self.owner)
        return self.travel<140.1
    def draw(self):
        p=self.origin;v=self.heading;r=self.travel
        if r>1:CombatVisuals.sweep(p,v,r,32.5,self.color,.85)
        for a in (-25,0,25):
            q=p+v.rotate(a)*r;CombatVisuals.comet(q,v.rotate(a),(169,250,231),18,5)
class EdgarGrapple(NewCombatShot):
    def __init__(self,owner,heading):
        super().__init__(owner,heading,'grapple',0,0,200.1,420.,5.,pierce=False);self.heading=heading;self.origin=owner.pos.copy()
    def update(self,dt,obstacles,fighters,bears):
        if not self.owner.alive or not self.owner.edgar_grapple:return False
        a=self.pos;step=min(self.life,dt);end=a+self.vel*step;self.life-=step
        wt,wall=first_wall_hit(a,end,self.radius,obstacles);t=wt if wt is not None else 2.;target=None
        for e in fighters:
            if e is self.owner or not e.alive or getattr(e,'lift_timer',0)>0 or e.jump_timer>0:continue
            h=segment_circle_entry(a,end,e.pos.x,e.pos.y,e.radius+self.radius)
            if h is not None and h<t:t=h;target=e;wall=None
        if target is not None or wall is not None:
            q=a+(end-a)*t
            if target is not None:dest=target.pos+self.heading*(target.radius+self.owner.radius+3)
            else:
                r=wall.rect;exit_distance=min((v for v in ((r.right-q.x)/self.heading.x if self.heading.x>1e-8 else (r.left-q.x)/self.heading.x if self.heading.x<-1e-8 else math.inf,(r.bottom-q.y)/self.heading.y if self.heading.y>1e-8 else (r.top-q.y)/self.heading.y if self.heading.y<-1e-8 else math.inf) if v>=0),default=0.)
                dest=q+self.heading*(exit_distance+self.owner.radius+6)
            if not blocked63(self.owner) and self.owner.root_timer<=0:
                # Allow clearance beyond the contacted target, not an arbitrary teleport.
                if start_edgar_jump(self.owner,dest,'gadget',max(200.1,distance(self.owner.pos,dest))):self.owner.edgar_gadget_speed=2.5
            self.owner.edgar_grapple=False;return False
        self.pos=end
        if self.life<=1e-8 or not ARENA.collidepoint(end):self.owner.edgar_grapple=False;return False
        return True
    def draw(self):smooth_draw132.line(screen,(216,206,244),self.owner.pos,self.pos,4);smooth_draw132.circle(screen,(152,121,213),self.pos,7)
def start_edgar_jump(f,target,kind,reach=200.1):
    end=nearby_landing(f,target,reach,current_obstacles)
    if end is None:return False
    f.jump_start=f.pos.copy();f.jump_end=end;f.jump_duration=max(.06,distance(f.pos,end)/233.4);f.jump_timer=f.jump_duration;f.jump_height=0.;f.jump_landing_pending=False;f.jump_trail_timer=0.;f.edgar_jump_kind=kind;f.edgar_jump_boost=hyper_on(f);f.gear_jump_damage=gear_damage(f);f.knockback_timer=0.;drop_knocked_ball(f);return True
def start_mina_dash(f):
    if getattr(f,'root_timer',0)>0:return
    if f.human:
        k=pygame.key.get_pressed();v=pygame.Vector2(int(k[pygame.K_d])-int(k[pygame.K_a]),int(k[pygame.K_s])-int(k[pygame.K_w]))
    else:v=f.velocity5.copy()
    if v.length_squared()>1e-6:f.mina_dash_dir=v.normalize();f.mina_dash_left=54.9
def spawn_mina_attack(f,heading,stage,damage,heal,boost,shots):
    if stage==2:shots.append(MinaFan(f,heading,damage,heal,boost))
    else:shots.append(NewCombatShot(f,heading,'mina'+str(stage+1),damage,MINA_CHARGE[stage],MINA_RANGES[stage],300.,MINA_WIDTHS[stage],pierce=False))
def punch63(f,heading,boost,shots):
    scale=f.damage/2160.*gear_damage(f);heal=.455 if f.star==1 else .35
    # Snapshot damage and range per cast. A delayed shot is not an input buffer.
    for i in range(4 if boost else 2):
        extra=i>=2;damage=1080*scale*(1.05 if boost else 1)*(.5 if extra else 1)
        shot=NewCombatShot(f,heading,'edgar',damage,4.175 if extra else 8.35,120. if extra else 60.,699.9 if extra else 350.1,30.,heal=heal)
        if i==0:shots.append(shot)
        else:f.edgar_punches.append([i*.10,shot])
def clear63(f):
    if not f.alive:return
    poco=poco_immune(f)
    if poco:f.burn_timer=0.
    if poco or getattr(f,"edgar_cc",0)>0:
        clear_spark_debuffs(f)
        clear_candy_status(f)
        f.stun_timer=0.;f.slow_timer=0.;f.silence_timer=0.;f.knockback_timer=0.;f.root_timer=0.;f.lift_timer=0.;f.lift_end=None;f.lift_root=False
def ai_advanced_specialists(bot,fighters,bears,dt,obstacles,shots):
    if getattr(bot,'lift_timer',0)>0:return
    if bot.name=='메그':return meg_ai(bot,fighters,bears,dt,obstacles,shots)
    if bot.name not in NEW63:return ai_ranged_specialists(bot,fighters,bears,dt,obstacles,shots)
    if blocked63(bot) or bot.knockback_timer>0:return
    enemy=get_target(bot,fighters,bears)
    if not enemy:return ai_ranged_specialists(bot,fighters,bears,dt,obstacles,shots)
    d=distance(bot.pos,enemy.pos);clear=not wall_blocks(bot.pos,enemy.pos,obstacles)
    aim=lead68(bot,enemy)
    if bot.name=='미나':
        if bot.gadget_choice==0 and bot.gadget_cd<=0:
            if any(getattr(p,'team',bot.team)!=bot.team and p.pos.distance_squared_to(bot.pos)<100**2 and not isinstance(p,(BottleField,PiperGrenade)) for p in shots):bot.use_gadget(aim,bears,fighters)
        if bot.super_charge>=100 and d<230 and clear:
            if bot.gadget_choice==1:bot.use_gadget(aim,bears,fighters)
            bot.use_super(aim,shots,fighters,bears)
        desired=110 if bot.mina_stage==2 else 160
        if d>desired+20 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        elif d<75 and bot.hp<bot.max_hp*.4:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*120,dt,obstacles)
        if clear and d<=bot.attack_range+10 and random.random()<dt*(1.2,7,45)[difficulty]:bot.attack(aim,shots,fighters,bears)
    else:
        if bot.gadget_choice==1 and d<105 and bot.hp<bot.max_hp*.75:bot.use_gadget(aim,bears,fighters)
        if bot.super_charge>=100 and 65<d<=205 and bot.hp>bot.max_hp*.3:
            bot.use_super(enemy.pos,shots,fighters,bears)
            if bot.super_charge<100 or bot.jump_timer>0:return
        if bot.gadget_choice==0 and 90<d<200 and bot.hp>bot.max_hp*.4:bot.use_gadget(aim,bears,fighters)
        if d>45 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        reach=120 if hyper_on(bot) else 60
        if clear and d<reach+10 and random.random()<dt*(1.5,9,50)[difficulty]:bot.attack(aim,shots,fighters,bears)
clear_poco_status = clear63

# ===== src/graphics/effect_visibility.py =====
def effect_visible(effect,view):
    pad=getattr(effect,'radius',None)
    if isinstance(effect,PrimoAttackEffect):pad=effect.length+effect.width+20
    if pad is None:return True
    p=effect.pos;pad+=12
    return view.left-pad<=p.x<=view.right+pad and view.top-pad<=p.y<=view.bottom+pad
# UI surfaces are cached; no game rules or attack calculations are changed.

# ===== src/ui/widgets.py =====
UI_DARK=(16,24,49)
UI_BLUE=(41,111,217)
UI_GOLD=(255,204,45)
UI_GREEN=(43,188,86)
UI_PURPLE=(150,76,224)
UI_TITLE=make_game_font(36,True)
UI_HERO=make_game_font(52,True)
UI_MED=make_game_font(23,True)
UI_SMALL=make_game_font(15,True)
UI_MODES={
 '쇼다운':((56,166,79),'skull','최후의 생존자'), '듀오 쇼다운':((43,156,111),'duo','2인 팀 생존전'),
 '녹아웃':((222,102,44),'skull','3판 2선승제'), '브롤 볼':((64,164,219),'ball','먼저 2골을 넣으세요'),
 '젬 그랩':((151,76,216),'gem','보석을 모아 지키세요'), '하이스트':((210,134,44),'safe','상대 금고를 파괴하세요'),
 '핫존':((215,78,100),'zone','구역을 점령하세요'), '바운티':((45,129,211),'star','별을 획득하세요'),
 '연습장':((91,127,165),'target','공격과 능력 연습'), '1대1':((198,86,55),'skull','전용 맵 · 3판 2선승제'),
 '바스켓 브롤':((220,132,46),'ball','움직이는 골대 · 5점'), '빅 게임':((156,77,190),'skull','거대 브롤러 1 대 5'),
 '로보 럼블':((67,149,130),'safe','무한 금고 방어'), '보스전':((180,64,74),'target','3인 협동 보스 처치')}
def ui_shade(color,amount):
    return tuple(max(0,min(255,c+amount)) for c in color)
@lru_cache(maxsize=12)
def ui_background(theme='blue'):
    surf=NativeSurface134((WIDTH,HEIGHT));a,b={'blue':((22,67,181),(15,32,94)), 'purple':((103,42,183),(42,18,91)), 'red':((177,49,78),(72,24,62)), 'gray':((103,111,126),(39,44,58)), 'win':((39,132,235),(20,45,132))}.get(theme,((22,67,181),(15,32,94)))
    for y in range(HEIGHT):
        t=y/HEIGHT;draw134.rect(surf,tuple(round(x+(z-x)*t) for x,z in zip(a,b)),(0,y,WIDTH,1))
    motif=NativeSurface134((WIDTH,HEIGHT),pygame.SRCALPHA)
    # Original diagonal panels and arena bolt emblems, cached per theme.
    for x in range(-HEIGHT,WIDTH+HEIGHT,176):
        draw134.polygon(motif,(164,218,255,12),[(x,0),(x+64,0),(x+HEIGHT+64,HEIGHT),(x+HEIGHT,HEIGHT)])
    for y in range(30,HEIGHT+100,140):
        for x in range(-45,WIDTH+90,170):
            cx=x+(70 if (y//140)%2 else 0);cy=y
            draw134.circle(motif,(185,223,255,16),(cx,cy),31,3)
            draw134.polygon(motif,(185,223,255,19),[(cx+5,cy-21),(cx-15,cy+3),(cx-1,cy+3),(cx-6,cy+21),(cx+17,cy-5),(cx+3,cy-5)])
    surf.blit(motif,(0,0));return surf

@lru_cache(maxsize=128)
def ui_plate(w,h,color,radius=10,selected=False):
    surf=pygame.Surface((w*2,(h+5)*2),pygame.SRCALPHA);r=pygame.Rect(0,0,w,h)
    radius=min(radius,max(2,h//3),max(2,w//3))
    asset_draw132.rect(surf,(8,13,32),r.move(0,5),border_radius=radius)
    asset_draw132.rect(surf,(16,20,40),r,border_radius=radius)
    inner=r.inflate(-6,-6)
    if inner.w<=0 or inner.h<=0:return native_scale134(surf,(w,h+5))
    asset_draw132.rect(surf,ui_shade(color,-48),inner,border_radius=max(2,radius-3))
    face=pygame.Rect(inner.x,inner.y,inner.w,max(1,inner.h-5))
    asset_draw132.rect(surf,color,face,border_radius=max(2,radius-3))
    if face.w>14 and face.h>10:
        asset_draw132.line(surf,ui_shade(color,47),(face.x+6,face.y+3),(face.right-7,face.y+3),2)
        if face.h>28:asset_draw132.line(surf,ui_shade(color,20),(face.x+7,face.y+6),(face.right-8,face.y+6),2)
    if selected:
        asset_draw132.rect(surf,(255,227,74),r,3,border_radius=radius)
        if w>35 and h>20:asset_draw132.line(surf,(255,249,184),(radius+3,2),(w-radius-3,2),1)
    return native_scale134(surf,(w,h+5))

def ui_card(rect,color=(38,70,135),selected=False,radius=10):
    r=pygame.Rect(rect);screen.blit(ui_plate(r.w,r.h,tuple(color),radius,bool(selected)),r.topleft);return r
def ui_fit(text,font,width):
    text=str(text)
    if font.size(text)[0]<=width:return text
    while text and font.size(text+'…')[0]>width:text=text[:-1]
    return text+'…'
def ui_label(text,x,y,color=WHITE,font=UI_MED,center=True,width=None):
    ui_text(ui_fit(text,font,width) if width else text,x,y,color,font,center)
@lru_cache(maxsize=128)
def ui_icon(kind,size,color=WHITE):
    # Vector icons drawn once per size/color, scaled from the same master grid.
    s=pygame.Surface((128,128),pygame.SRCALPHA);dark=(24,27,48);c=color
    def poly(pts):asset_draw132.polygon(s,dark,pts);asset_draw132.polygon(s,c,pts,0);asset_draw132.polygon(s,dark,pts,2)
    if kind in ('skull','duo'):
        asset_draw132.circle(s,dark,(32,28),23);asset_draw132.circle(s,c,(32,28),20);asset_draw132.rect(s,c,(20,36,24,18),border_radius=4)
        for x in (24,40):asset_draw132.ellipse(s,dark,(x-5,23,10,12))
        asset_draw132.polygon(s,dark,[(32,34),(28,40),(36,40)])
        for x in (28,36):asset_draw132.line(s,dark,(x,48),(x,54),2)
        if kind=='duo':asset_draw132.circle(s,dark,(50,48),12);asset_draw132.circle(s,c,(50,48),9);asset_draw132.circle(s,dark,(47,46),2);asset_draw132.circle(s,dark,(53,46),2)
    elif kind=='claw':poly([(25,57),(39,57),(39,37),(53,25),(53,9),(43,6),(43,21),(32,29),(21,21),(21,6),(11,9),(11,25),(25,37)])
    elif kind=='gem':poly([(32,3),(55,20),(48,49),(32,61),(16,49),(9,20)]);asset_draw132.lines(s,ui_shade(c,-55),False,[(9,20),(32,29),(55,20)],3);asset_draw132.line(s,ui_shade(c,45),(32,4),(32,29),3)
    elif kind=='ball':
        asset_draw132.circle(s,dark,(32,32),29);asset_draw132.circle(s,c,(32,32),25);asset_draw132.polygon(s,dark,[(32,20),(44,29),(39,44),(25,44),(20,29)])
        for a in range(5):
            v=pygame.Vector2(0,-1).rotate(a*72);asset_draw132.line(s,dark,(32+v.x*12,32+v.y*12),(32+v.x*25,32+v.y*25),3)
    elif kind=='safe':
        asset_draw132.rect(s,dark,(5,8,54,49),border_radius=8);asset_draw132.rect(s,c,(9,12,46,41),border_radius=5);asset_draw132.circle(s,dark,(32,32),13,3)
        for a in range(0,360,90):v=pygame.Vector2(0,13).rotate(a);asset_draw132.line(s,dark,(32,32),(32+v.x,32+v.y),4)
    elif kind in ('zone','target'):
        for r in (26,17,7):asset_draw132.circle(s,dark,(32,32),r+2,5);asset_draw132.circle(s,c,(32,32),r,4)
        if kind=='target':asset_draw132.line(s,c,(32,32),(54,10),5)
    elif kind=='star':poly([(32+math.cos(i*math.pi/5-math.pi/2)*(29 if i%2==0 else 13),32+math.sin(i*math.pi/5-math.pi/2)*(29 if i%2==0 else 13)) for i in range(10)])
    elif kind=='trophy':
        poly([(15,10),(49,10),(46,30),(38,39),(36,49),(47,49),(47,56),(17,56),(17,49),(28,49),(26,39),(18,30)])
        asset_draw132.arc(s,c,(4,12,23,24),math.pi/2,math.pi*1.6,5);asset_draw132.arc(s,c,(37,12,23,24),-math.pi/2,math.pi/2,5)
    elif kind=='coin':asset_draw132.circle(s,dark,(32,32),28);asset_draw132.circle(s,c,(32,32),24);asset_draw132.circle(s,ui_shade(c,-55),(32,32),17,3);asset_draw132.line(s,ui_shade(c,40),(32,20),(32,44),5)
    elif kind in ('bolt','hyper'):poly([(35,3),(13,35),(28,35),(24,61),(53,26),(37,26),(42,3)])
    elif kind=='gadget':
        asset_draw132.circle(s,dark,(32,32),27);asset_draw132.circle(s,c,(32,32),23,6);asset_draw132.circle(s,c,(32,32),8)
        for a in range(0,360,90):v=pygame.Vector2(0,21).rotate(a);asset_draw132.circle(s,c,(32+v.x,32+v.y),6)
    elif kind=='back':poly([(29,8),(5,32),(29,56),(29,40),(58,40),(58,24),(29,24)])
    elif kind=='play':poly([(17,6),(56,32),(17,58)])
    elif kind=='shield':poly([(32,4),(55,13),(52,38),(43,51),(32,60),(21,51),(12,38),(9,13)]);asset_draw132.line(s,ui_shade(c,-70),(32,12),(32,49),3)
    elif kind=='plus':poly([(24,7),(40,7),(40,24),(57,24),(57,40),(40,40),(40,57),(24,57),(24,40),(7,40),(7,24),(24,24)])
    elif kind=='heart':
        asset_draw132.circle(s,c,(20,23),15);asset_draw132.circle(s,c,(44,23),15);poly([(7,25),(57,25),(32,57)])
    elif kind=='check':asset_draw132.lines(s,dark,False,[(9,31),(25,47),(55,14)],12);asset_draw132.lines(s,c,False,[(9,31),(25,47),(55,14)],7)
    elif kind=='map':poly([(5,12),(23,5),(42,14),(59,6),(59,51),(42,59),(23,50),(5,58)]);asset_draw132.lines(s,ui_shade(c,-65),False,[(23,5),(23,50),(42,59),(42,14)],3)
    else:asset_draw132.circle(s,c,(32,32),23,6);asset_draw132.circle(s,c,(32,32),7)
    return native_scale134(s,(size,size))
def ui_put_icon(kind,x,y,size,color=WHITE):
    im=ui_icon(kind,size,tuple(color));screen.blit(im,im.get_rect(center=(int(x),int(y))))
def ui_button(rect,label,color=UI_BLUE,selected=False,icon=None,hover=False,font=None):
    r=pygame.Rect(rect);ui_card(r,ui_shade(color,12) if hover else color,selected)
    f=font or (UI_MED if r.h>=52 else FONT if r.h>=40 else UI_SMALL)
    if icon:
        sz=min(34,r.h-14);ui_put_icon(icon,r.x+sz//2+13,r.centery,sz);ui_label(label,r.centerx+sz//2+5,r.centery-2,WHITE,f,width=r.w-sz-34)
    else:ui_label(label,r.centerx,r.centery-2,WHITE,f,width=r.w-16)
    return r
@lru_cache(maxsize=24)
def ui_map_large(mode,choice,cells):
    return pygame.transform.smoothscale(map_preview(mode,choice,cells),(130,66))
@lru_cache(maxsize=10)
def ui_stage(theme):
    s=NativeSurface134((540,430),pygame.SRCALPHA)
    for i in range(7,0,-1):draw134.ellipse(s,(255,255,255,4+i*2),(270-i*32,198-i*28,i*64,i*56))
    draw134.circle(s,(120,212,255,35),(270,196),132,4)
    draw134.circle(s,(120,212,255,20),(270,196),156,2)
    for x in (78,462):
        draw134.polygon(s,(173,222,255,35),[(x-8,166),(x+5,148),(x+2,162),(x+13,162),(x-4,181),(x,166)])
    draw134.ellipse(s,(13,41,100,110),(59,337,422,73));draw134.ellipse(s,(15,32,75),(70,330,400,66));draw134.ellipse(s,(37,100,190),(70,316,400,67));draw134.ellipse(s,(110,190,250),(75,320,390,58),3)
    return s
# Replace flat HUD panels with the same outlined visual language.
def hud_panel(rect,color=(39,48,73),radius=11):
    return ui_card(rect,color,False,radius)
# Match-end and pause screens have actual clickable menu/retry/continue buttons.
def draw_result_base(player,fs,result,mode,page=0):
    win=match_won(player,result)
    tie='무승부' in result;theme='win' if win else 'gray' if tie else 'red'
    screen.blit(ui_background(theme),(0,0))
    smooth_draw132.polygon(screen,(13,26,60),[(228,8),(772,8),(806,77),(194,77)])
    smooth_draw132.line(screen,UI_GOLD if win else (250,155,173),(195,76),(805,76),3)
    ui_label('승리!' if win else '무승부' if tie else '패배',500,44,UI_GOLD if win else WHITE,UI_HERO)
    ui_label(mode+'  ·  '+result,500,89,WHITE,FONT,width=850)
    star=max(fs,key=lambda f:f.stat_damage+f.stat_heal*.5+f.stat_kills*1000)
    ui_card((26,123,242,452),(35,69,139) if win or tie else (117,44,76))
    screen.blit(lobby_sprite(player.name,188),(53,150));ui_label(player.name,147,355,WHITE,UI_TITLE)
    ui_put_icon('trophy',84,410,34,UI_GOLD);ui_label('0' if tie else '+8' if win else '최대 -3',159,410,UI_GOLD if win else (255,156,164),UI_MED)
    ui_label('처치 '+str(player.stat_kills)+'  /  사망 '+str(player.stat_deaths),147,461,WHITE,FONT)
    ui_label('피해 '+f'{int(player.stat_damage):,}',147,496,WHITE,FONT);ui_label('회복 '+f'{int(player.stat_heal):,}',147,531,(156,255,166),FONT)
    ui_card((286,123,688,452),(27,43,83));ui_label('경기 통계',315,151,WHITE,FONT,False)
    ui_label('★ 스타 플레이어 '+star.name,845,151,UI_GOLD,UI_SMALL)
    for x,s in [(439,'브롤러'),(650,'처치 / 사망'),(785,'피해량'),(918,'회복량')]:ui_label(s,x,187,(181,214,255),UI_SMALL)
    rows=[f for f in fs if f.team==player.team]+[f for f in fs if f.team!=player.team]
    for i,f in enumerate(rows[page*10:page*10+10]):
        y=207+i*34;col=(36,93,159) if f.team==player.team else (133,52,76)
        smooth_draw132.rect(screen,(14,23,45),(300,y-1,660,32),border_radius=6)
        smooth_draw132.rect(screen,col,(301,y,658,30),border_radius=5)
        if f is star:smooth_draw132.rect(screen,UI_GOLD,(301,y,658,30),2,border_radius=5)
        screen.blit(life_portrait(f.name,True),(309,y));ui_label(f.name+('  (나)' if f is player else '')+(' ★' if f is star else ''),345,y+5,WHITE,UI_SMALL,False,width=220)
        ui_label(f'{f.stat_kills} / {f.stat_deaths}',650,y+15,WHITE,UI_SMALL);ui_label(f'{int(f.stat_damage):,}',785,y+15,WHITE,UI_SMALL);ui_label(f'{int(f.stat_heal):,}',918,y+15,(177,255,183),UI_SMALL)
    if len(rows)>10:ui_label(f'Page {page+1}/{(len(rows)+9)//10} · PgUp/PgDn',840,565,WHITE,SMALL)
    ui_button((330,603,340,45),'다시 플레이  [ENTER]',(222,155,25),icon='play');ui_button((710,603,264,45),'메뉴  [ESC]',UI_BLUE,icon='back')
    ui_label('기존 전적과 보상은 자동 저장됩니다.',500,675,(210,229,255),SMALL)
def ui_pause_screen():
    screen.blit(result_overlay,(0,0));ui_card((270,181,460,338),(31,59,119));ui_label('일시정지',500,235,WHITE,UI_TITLE)
    ui_button((340,296,320,64),'계속 플레이  [P]',UI_GREEN,icon='play');ui_button((340,385,320,64),'메뉴  [ESC]',UI_BLUE,icon='back')
    ui_label('F11 전체화면',500,486,WHITE,SMALL)

# ===== src/components/gears.py =====
GEAR_INFO={
 '피해':((151,70,65),'target','HP 50% 미만일 때 일반·특수 공격 피해 +15%.'),
 '보호막':((46,116,181),'shield','추가 보호막 900 HP. 최대 체력일 때 10초에 걸쳐 회복.'),
 '속도':((61,150,115),'bolt','덤불 안에서 이동 속도 +15%.'),
 '회복':((44,138,73),'plus','자연 회복량 +50%: 최대 HP의 13% → 19.5%.'),
 '가젯 쿨타임':((45,119,145),'gadget','가젯 재사용 대기시간 15% 감소.'),
 '시야':((117,80,170),'target','피해를 입힌 적의 덤불 속 위치를 2초 동안 우리 팀에 공개.')}
GEAR_NAMES=tuple(GEAR_INFO)
def normalized_gears(value):
    result=[None,None]
    if isinstance(value,(list,tuple)):
        for i,g in enumerate(value[:2]):
            if isinstance(g,str) and g in GEAR_INFO and g not in result:result[i]=g
    return result
for _gear_name in NAMES:
    _data=profile['brawlers'][_gear_name];_data['gears']=normalized_gears(_data.get('gears'))
def equip_gear(name,slot,gear):
    if name not in NAMES or slot not in (0,1) or (gear is not None and gear not in GEAR_INFO):return
    loadout=profile['brawlers'][name]['gears']
    if gear is not None and loadout[1-slot]==gear:loadout[1-slot]=None
    loadout[slot]=gear;save_profile()
def has_gear(f,gear):return gear in getattr(f,'gears',())
def gear_damage(f):return 1.15 if has_gear(f,'피해') and f.hp<f.max_hp*.5 else 1.
def reset_gear_state(f):
    f.gear_shield=900. if f.alive and has_gear(f,'보호막') else 0.
    f.gear_reveal={};f.gear_shield_hit=False
def set_gears(f,gears):
    f.gears=tuple(g for g in normalized_gears(gears) if g is not None);reset_gear_state(f)
def tick_gear_reveal(f,dt):
    timers=getattr(f,'gear_reveal',None)
    if timers:
        for team in tuple(timers):
            left=timers[team]-dt
            if left<=1e-8:del timers[team]
            else:timers[team]=left
def reveal_gear_hit(target,attacker,actual):
    if actual>0 and target.alive and attacker is not None and attacker.team!=target.team and has_gear(attacker,'시야'):
        if not hasattr(target,'gear_reveal'):target.gear_reveal={}
        target.gear_reveal[attacker.team]=2.
def draw_gear_hud(p):
    for i,name in enumerate(p.gears):
        active=gear_damage(p)>1 if name=='피해' else any(r.collidepoint(p.pos) for r in bush_rects(current_obstacles)) if name=='속도' else getattr(p,'gear_shield',0)>0 if name=='보호막' else True
        label=name+(f' {math.ceil(p.gear_shield)}/900' if name=='보호막' else ' · ON' if active else ' · 대기')
        ui_text(label,207,658+20*i,(150,230,255) if active else (175,180,190),SMALL)

# ===== src/core/fixed_step.py =====
SIM_DT68=1/120
MAX_STEPS68=8
perf68={}
perf_history68=deque(maxlen=240)
perf_snapshot68=(0.,0.,0.,0.,0.,0.)
perf_fps68=(0.,0.)
perf_last68=0.
_tick68=0
_path_budget68=2
_ai_running68=False
def fixed_steps68(accumulator,frame_dt):
    total=max(0.,accumulator)+max(0.,min(.10,frame_dt))
    steps=min(MAX_STEPS68,int((total+1e-10)/SIM_DT68))
    return max(0.,min(SIM_DT68-1e-10,total-steps*SIM_DT68)),steps
def reset_perf68():
    global _tick68,_ai_running68,perf_last68,perf_snapshot68,perf_fps68,_ai_rays131_key,_ai_rays131
    _ai_rays131_key=None;_ai_rays131=()
    _tick68=0;_ai_running68=False;perf_history68.clear();perf68.clear();perf_last68=0.
    perf_snapshot68=(0.,0.,0.,0.,0.,0.);perf_fps68=(0.,0.)
def finish_perf68(dt,cpu):
    global perf_last68,perf_snapshot68,perf_fps68
    if not diagnostics:return
    perf_history68.append((dt,cpu,perf68.get('sim',0.),perf68.get('ai',0.),perf68.get('shots',0.),perf68.get('render',0.),perf68.get('present',0.)))
    now=perf_counter()
    if now-perf_last68>=.3:
        perf_last68=now;n=len(perf_history68)
        if n:
            perf_snapshot68=tuple(sum(row[i] for row in perf_history68)/n*1000 for i in range(1,7))
            durations=sorted((row[0] for row in perf_history68 if row[0]>0),reverse=True)
            if durations:
                slow=durations[:max(1,math.ceil(len(durations)*.01))]
                perf_fps68=(len(durations)/sum(durations),len(slow)/sum(slow))
def draw_perf68(shots,steps):
    cpu,sim,ai,coll,render,flip=perf_snapshot68
    ui_text(f'CPU {cpu:.1f} · AI {ai:.1f} · 충돌 {coll:.1f}ms',207,658,WHITE,SMALL)
    ui_text(f'120Hz · {steps}틱 · 1% Low {perf_fps68[1]:.0f} · 탄 {shots}',207,678,WHITE,SMALL)
def replay_enabled68():return bool(settings.get('goal_replay',graphics_level!=0))
def toggle_replay68():
    settings['goal_replay']=not replay_enabled68();save_profile()
def begin_tick68(fighters,bears,shots):
    global _tick68,_path_budget68
    _tick68+=1;_path_budget68=2
    for f in (*fighters,*bears):
        if f.alive and not (fear_active(f) and getattr(f,"fear_pass",False)) and not is_floating(f) and not getattr(f,'jump_timer',0) and not getattr(f,'jump_landing_pending',False) and not getattr(f,'_damian_bounce128',False) and not (getattr(f,'mortis_bat',False) and getattr(f,'mortis_left',0)) and not valid_position(f.pos,movement_radius(f),actor_terrain127(f,current_obstacles)):
            f.pos=recover_actor_position(f.pos,movement_radius(f),actor_terrain127(f,current_obstacles))
            if hasattr(f,'ai_path'):f.ai_path.clear();f.ai_path_timer=0.
        f._prev68=f.pos.copy();f._alive68=f.alive;f._height68=getattr(f,'jump_height',0.);f._air127=bool(getattr(f,'jump_timer',0)>0 or getattr(f,'jump_landing_pending',False) or getattr(f,'mortis_bat',False) or getattr(f,'_damian_bounce128',False))
def end_tick68(fighters,bears):
    for f in (*fighters,*bears):
        old=getattr(f,'_prev68',None)
        if old is None or not getattr(f,'_alive68',False) or not f.alive or old.distance_squared_to(f.pos)>65**2:
            f._prev68=f.pos.copy();f._actual_vel68=pygame.Vector2();f._height68=getattr(f,'jump_height',0.)
        else:f._actual_vel68=(f.pos-old)/SIM_DT68

# ===== src/graphics/actors.py =====
def draw_cube_count(f):
    if active_mode not in CUBE_MODES or f.name not in NAMES or is_shadow(f):return
    x,y=round(f.pos.x),round(f.pos.y-getattr(f,'jump_height',0)-113)
    r=pygame.Rect(x-17,y-8,14,14);smooth_draw132.rect(screen,(38,88,43),r.inflate(4,4),border_radius=4)
    smooth_draw132.rect(screen,(112,245,91),r,border_radius=3);smooth_draw132.rect(screen,(223,255,165),r,1,border_radius=3)
    smooth_draw132.line(screen,(245,255,190),(r.centerx-4,r.centery),(r.centerx+4,r.centery),2);smooth_draw132.line(screen,(245,255,190),(r.centerx,r.centery-4),(r.centerx,r.centery+4),2)
    draw_text(str(f.cubes),x+3,y-9,WHITE,SMALL)

def draw_actor68(f,alpha):
    # Interpolate only visual positions, never hitboxes, aiming or AI state.
    old=getattr(f,'_prev68',None);p=f.pos;h=getattr(f,'jump_height',None)
    if old is None or old.distance_squared_to(p)>65**2 or not getattr(f,'_alive68',False):
        draw_rebuild(f) if getattr(f,'rebuild_timer',0)>0 else f.draw();draw_cube_count(f);draw_fear_badge(f);draw_spark_status(f);return
    try:
        f.pos=old.lerp(p,clamp(alpha,0.,1.))
        if h is not None:f.jump_height=getattr(f,'_height68',h)+(h-getattr(f,'_height68',h))*clamp(alpha,0.,1.)
        draw_rebuild(f) if getattr(f,"rebuild_timer",0)>0 else f.draw()
        draw_cube_count(f);draw_fear_badge(f);draw_spark_status(f)
    finally:
        f.pos=p
        if h is not None:f.jump_height=h
def in_view68(p,r,view):return view.left-r<=p.x<=view.right+r and view.top-r<=p.y<=view.bottom+r
def fire_visible68(zone,view):return any(in_view68(p,24,view) for p,_ in zone.points)
def shot_visible68(s,view):
    if isinstance(s,SparkOrb):return not s.spent and (in_view68(s.pos,35,view) or any(in_view68(p,35,view) for p in s.stop_marks))
    if isinstance(s,SparkTrail):return any(in_view68((a+b)*.5,a.distance_to(b)*.5+12,view) for a,b,_ in s.segments)
    if isinstance(s,MegShot) and s.throw:return in_view68((s.start+s.pos)*.5,s.start.distance_to(s.pos)*.5+40,view)
    if isinstance(s,BottleField):
        return any(in_view68(p,s.radius+80,view) or (not landed and in_view68(s.pos,330,view)) for p,_,_,landed in s.bottles)
    if isinstance(s,ChesterBomb):return in_view68(s.pos,110,view) or in_view68(s.end,65,view)
    if isinstance(s,(PocoWave,MinaFan)):return in_view68(s.origin,getattr(s,'reach',145)+40,view)
    if isinstance(s,EdgarGrapple):return in_view68(s.owner.pos,220,view) or in_view68(s.pos,20,view)
    if isinstance(s,NewCombatShot):return any(in_view68(r['p'],s.radius+30,view) for r in s.rays)
    return in_view68(s.pos,getattr(s,'radius',15)+25,view)

# ===== src/ai/difficulty131.py =====
def ai_action_ready131(bot,kind):
    if _tick68<getattr(bot,'_reaction131',0):return False
    key='_ai_due131_'+kind
    due=getattr(bot,key,None)
    if due is None:
        ai_wait131(bot,kind,.20,.40);return False
    return _tick68>=due

def ai_wait131(bot,kind,lo,hi):
    setattr(bot,'_ai_due131_'+kind,_tick68+max(1,round(random.uniform(lo,hi)/SIM_DT68)))

def easy_aim131(bot,target):
    q=pygame.Vector2(target);delta=q-bot.pos
    if delta.length_squared()<4:return q
    # Small melee/area errors, larger ranged errors; no damage or speed modifiers.
    spread=7 if bot.attack_range<110 else 16
    return bounded_point(bot.pos+delta.rotate(random.uniform(-spread,spread)))

_ai_rays131_key=None
_ai_rays131=()
def danger_rays131(shots,obstacles=None):
    global _ai_rays131_key,_ai_rays131
    key=(_tick68,id(shots),id(obstacles))
    if key==_ai_rays131_key:return _ai_rays131
    rows=[]
    for shot in shots:
        if isinstance(shot,(BottleField,PiperGrenade,EdgarGrapple,PocoWave,MinaFan,DougHotdog)):continue
        if isinstance(shot,NewCombatShot):
            if shot.speed<=0:continue
            rays=((r['p'],r['v']*shot.speed,r['left']/shot.speed) for r in shot.rays)
        else:rays=((getattr(shot,'pos',None),getattr(shot,'vel',None),getattr(shot,'life',0.)),)
        for p,v,life in rays:
            if p is None or v is None or life<=0 or v.length_squared()<1:continue
            duration=min(.65,life)
            if isinstance(shot,SurgeBolt) and shot.reflect127 and shot.kind127=='main' and obstacles is not None:
                speed=v.length();elapsed=0.
                # Bound prediction work only, never the actual number of bounces.
                for i,(a,b) in enumerate(surge_reflection_path128(p,v.normalize(),speed*duration,obstacles)):
                    if i>=16:break
                    length=a.distance_to(b);segment=length/speed
                    if segment>1e-7:
                        vel=direction(a,b)*speed
                        rows.append((shot,a-vel*elapsed,vel,min(duration,elapsed+segment),elapsed))
                    elapsed+=segment+.08/speed
                    if elapsed>=duration:break
            else:rows.append((shot,p.copy(),v.copy(),duration,0.))
    _ai_rays131_key=key;_ai_rays131=tuple(rows);return _ai_rays131

def ray_risk131(pos,velocity,rays):
    risk=0.
    for row in rays:
        p,v,life,r=row[:4];start=row[4] if len(row)>4 else 0.
        relative=p-pos;dv=v-velocity
        t=clamp(-relative.dot(dv)/max(1e-9,dv.length_squared()),start,life)
        distance2=(relative+dv*t).length_squared()
        if distance2<r*r:risk+=(1.-distance2/(r*r))*(1.5-t)+1.
    return risk

def hard_dodge131(bot,shots,obstacles):
    if getattr(bot,'invulnerable_timer',0)>0 or getattr(bot,'root_timer',0)>0 or getattr(bot,'spark_root_left',0)>0:return None
    local=[];pos=bot.pos;radius=movement_radius(bot)
    for shot,p,v,life,start in danger_rays131(shots,obstacles):
        if getattr(shot,'team',bot.team)==bot.team:continue
        reach=bot.radius+getattr(shot,'radius',5)+8
        rel=pos-p;t=clamp(rel.dot(v)/v.length_squared(),start,life)
        d2=(rel-v*t).length_squared()
        if d2>(reach+75)**2 or (rel-v*start).length_squared()>420**2:continue
        reflecting=isinstance(shot,SurgeBolt) and shot.reflect127 and shot.kind127=='main'
        if not reflecting and wall_blocks(p+v*start,p+v*t,obstacles) and not getattr(shot,'reflect',False) and getattr(getattr(shot,'owner',None),'name','')!='모티스':continue
        local.append((d2,t,p,v,life,reach,start))
    if not local:return None
    local.sort(key=lambda row:(row[0],row[1]));rays=[row[2:] for row in local[:12]]
    speed=fixed_speed(bot,bot.speed*(1.2 if hyper_on(bot) else 1.))
    still=pygame.Vector2();baseline=ray_risk131(pos,still,rays)
    current=getattr(bot,'_actual_vel68',still)
    if baseline<=0 and ray_risk131(pos,current,rays)<=0:return None
    horizon=.48;terrain=actor_terrain127(bot,obstacles);hazards=tuple(_candy_hazards68(bot,shots))
    enemy=getattr(bot,'_target68',None);speakers=tuple(d for d in enemy_devices(bot.team) if isinstance(d,DamianSpeaker))
    def cost(end,risk):
        penalty=_hazard_depth68(end,hazards)*.3
        if enemy is not None and enemy.alive:
            desired=bot.attack_range*(.6 if bot.attack_range<110 else .82)
            penalty+=abs(end.distance_to(enemy.pos)-desired)*.012
        return risk,penalty
    # Zero vector is deliberate hold, None is no threat. Risk wins before positioning.
    best=still;best_score=cost(pos,baseline)
    for angle in range(0,360,45):
        d=pygame.Vector2(1,0).rotate(angle);end=move_circle(pos,d*speed*horizon,radius,terrain)
        if end.distance_squared_to(pos)<16 or storm_contains73(end):continue
        if any(device_entry127(pos,end,device,radius) is not None for device in speakers):continue
        risk=ray_risk131(pos,(end-pos)/horizon,rays)
        if risk>=baseline-1e-8:continue
        score=cost(end,risk)
        if score<best_score:best_score=score;best=d
    return best

# ===== src/ai/tactics.py =====
def lead68(bot,target,projectile_speed=None,full=False):
    if bot.name not in LEAD_SPEEDS or bot.name=='에드거' or (bot.name=='스타 노바' and bot.nova_form_timer>0):return target.pos
    speed=projectile_speed if projectile_speed is not None else (400. if bot.name=='메그' and not bot.meg_mech else LEAD_SPEEDS[bot.name])
    r=target.pos-bot.pos
    v=getattr(target,'_actual_vel68',None)
    if v is None:v=getattr(target,'velocity5',None)
    if v is None:return target.pos
    if v.length_squared()>240**2:v=pygame.Vector2()
    a=v.length_squared()-speed*speed;b=2*r.dot(v);c=r.length_squared();t=math.sqrt(c)/speed
    disc=b*b-4*a*c
    if abs(a)>1e-7 and disc>=0:
        roots=[x for x in ((-b-math.sqrt(disc))/(2*a),(-b+math.sqrt(disc))/(2*a)) if x>=0]
        if roots:t=min(roots)
    t=min(1.25 if bot.name=='발리' else .9,t)*(1. if full else (.12,.85,1.)[difficulty])
    q=bounded_point(target.pos+v*t)
    if bot.name not in ('발리','시리우스','더그') and wall_blocks(bot.pos,q,current_obstacles) and not wall_blocks(bot.pos,target.pos,current_obstacles):return target.pos
    return q
def find_bot_path(start,goal,radius,obstacles):
    global _path_budget68
    if _ai_running68:
        if _path_budget68<=0:return []
        _path_budget68-=1
    return compute_bot_path(start,goal,radius,obstacles)
def safe_approach125(bot,target,obstacles):
    """Outside a hazard, keep pursuing the goal via a safe local tangent."""
    n=storm_state['rings']
    if n and not storm_contains73(bot.pos) and storm_contains73(target):
        pad=n*TILE; margin=max(0.,min(15.,min(ARENA.w-2*pad,ARENA.h-2*pad)/2-1))
        target=pygame.Vector2(clamp(target.x,ARENA.left+pad+margin,ARENA.right-pad-margin),clamp(target.y,ARENA.top+pad+margin,ARENA.bottom-pad-margin))
    if getattr(bot,'invulnerable_timer',0)>0:return target
    hazards=tuple(_candy_hazards68(bot,getattr(bot,'_tactic_shots68',())))
    start=bot.pos
    if not hazards or _hazard_depth68(start,hazards)>0:return target
    delta=target-start
    if delta.length_squared()<4:return target
    heading=delta.normalize();radius=movement_radius(bot)
    look=min(75.,delta.length())
    if all(segment_circle_entry(start,start+heading*look,p.x,p.y,r) is None for p,r in hazards):
        bot._hazard_side125=0;return target
    # Choose safe tangents with a small persistent side preference to avoid oscillation.
    best=None;best_score=-float('inf');side=getattr(bot,'_hazard_side125',0)
    for angle in (30,-30,60,-60,90,-90,120,-120,150,-150,180):
        d=heading.rotate(angle);q=move_circle(start,d*65,radius,obstacles)
        if q.distance_squared_to(start)<12**2 or storm_contains73(q):continue
        if any(segment_circle_entry(start,q,p.x,p.y,r) is not None for p,r in hazards):continue
        sign=1 if angle>0 else -1
        score=(delta.length()-target.distance_to(q))+.25*q.distance_to(start)+(12 if sign==side else 0)
        if score>best_score:best,best_score=q,score;chosen=sign
    if best is not None:bot._hazard_side125=chosen;return best
    for angle in (60,-60,90,-90,120,-120,180):
        q=move_circle(start,heading.rotate(angle)*22,radius,obstacles)
        if q.distance_squared_to(start)<4 or storm_contains73(q):continue
        if all(segment_circle_entry(start,q,p.x,p.y,r) is None for p,r in hazards):return q
    # Truly enclosed: wait/attack rather than stepping directly into the field.
    return start.copy()

def bot_move_toward(bot,target,dt,obstacles):
    if getattr(bot,"_storm_steering",False):return
    target=safe_approach125(bot,pygame.Vector2(target),obstacles)
    # Cache unobstructed-path checks briefly; immediate movement collision remains exact.
    due=getattr(bot,'_direct_due68',-1);goal=getattr(bot,'_direct_goal68',None)
    if _tick68>=due or goal is None or goal.distance_squared_to(target)>30**2 or getattr(bot,'_direct_geometry',None)!=getattr(obstacles,'revision',None):
        _,wall=first_movement_wall_hit(bot.pos,target,movement_radius(bot),obstacles,True)
        bot._direct68=wall is None;bot._direct_due68=_tick68+8;bot._direct_goal68=target.copy();bot._direct_geometry=getattr(obstacles,'revision',None)
    if getattr(bot,'_direct68',False):
        bot.ai_path.clear();bot.ai_path_timer=0.
        if bot.pos.distance_squared_to(target)>4:
            v=direction(bot.pos,target);bot.move(v.x,v.y,dt,obstacles)
        return
    if _path_budget68<=0 and not bot.ai_path:
        # Yield the expensive route calculation to a later tick, not a blocked shortcut.
        return
    return follow_bot_path(bot,target,dt,obstacles)
def threat68(bot,shots,obstacles):
    if difficulty==2:return hard_dodge131(bot,shots,obstacles)
    best=None;soon=.43
    for s in shots:
        if getattr(s,'team',bot.team)==bot.team:continue
        if isinstance(s,(BottleField,PiperGrenade,EdgarGrapple,PocoWave,MinaFan,DougHotdog)):continue
        if isinstance(s,NewCombatShot):rays=((r['p'],r['v']*s.speed,r['left']/s.speed) for r in s.rays)
        else:rays=((s.pos,getattr(s,'vel',pygame.Vector2()),max(0.,getattr(s,'life',0.))),)
        for p,v,life in rays:
            vv=v.length_squared()
            if vv<1 or p.distance_squared_to(bot.pos)>300**2:continue
            rel=bot.pos-p;t=rel.dot(v)/vv
            if not 0<t<min(soon,life):continue
            r=bot.radius+getattr(s,'radius',5)+8
            if (rel-v*t).length_squared()>r*r:continue
            if wall_blocks(p,p+v*t,obstacles) and not getattr(s,'reflect',False) and getattr(s.owner,'name','')!='모티스':continue
            side=pygame.Vector2(-v.y,v.x).normalize()
            def quality(d):
                end=move_circle(bot.pos,d*45,movement_radius(bot),obstacles)
                return end.distance_squared_to(p+v*t)+end.distance_squared_to(bot.pos)*2
            best=max((side,-side),key=quality);soon=t
    return best
def _edge_distance68(point):
    return min(point.x-ARENA.left, ARENA.right-point.x,
               point.y-ARENA.top, ARENA.bottom-point.y)

def _nearest_edge68(point):
    values=(point.x-ARENA.left, ARENA.right-point.x,
            point.y-ARENA.top, ARENA.bottom-point.y)
    return min(range(4),key=values.__getitem__)

def _corner_distance68(point):
    return min(point.distance_to(pygame.Vector2(x,y))
               for x in (ARENA.left,ARENA.right) for y in (ARENA.top,ARENA.bottom))

def _corner_pressure68(point):
    # Distance to the two nearest perpendicular boundaries, not just one wall.
    return min(point.x-ARENA.left,ARENA.right-point.x),min(point.y-ARENA.top,ARENA.bottom-point.y)

def _candy_hazards68(bot,shots):
    for shot in shots:
        if getattr(shot,'team',bot.team)==bot.team:continue
        if isinstance(shot,ChesterField) and shot.life>1e-8 and (shot.damage or not poco_immune(bot)):
            yield shot.pos,shot.radius+bot.radius+7
        elif isinstance(shot,DamianFlame) and shot.life>1e-8 and shot.owner.alive and shot.cast==shot.owner.damian_cast:
            yield shot.pos,shot.radius+bot.radius+7
        elif isinstance(shot,ChesterBomb) and 0<shot.life<=.50:
            # Do not flee a cosmetic cloud or an already attached DOT.
            yield shot.end,(180 if shot.enhanced else 60)+bot.radius+7

def _hazard_depth68(point,hazards):
    return sum(max(0.,r-point.distance_to(p)) for p,r in hazards)

def candy_escape68(bot,shots,obstacles,enemy):
    if getattr(bot,'invulnerable_timer',0)>0:return None
    # Cache the local escape calculation for 8 simulation ticks; invalidated by new hazards.
    hazards=tuple(_candy_hazards68(bot,shots))
    if not hazards or _hazard_depth68(bot.pos,hazards)<=0:
        bot._candy_escape_cache68=None;return None
    key=tuple((round(p.x),round(p.y),r) for p,r in hazards)
    cached=getattr(bot,'_candy_escape_cache68',None)
    if cached is not None and cached[0]==key and _tick68<cached[1] and cached[2].distance_squared_to(bot.pos)>8**2:
        return cached[2]
    radius=movement_radius(bot);start=bot.pos;depth=_hazard_depth68(start,hazards)
    best=None;best_score=-1e18
    for angle in range(0,360,30):
        d=pygame.Vector2(1,0).rotate(angle)
        for length in (55,115,205):
            q=bounded_point(start+d*length,radius+2)
            if q.distance_squared_to(start)<20**2 or not valid_position(q,radius,obstacles) or storm_contains73(q):continue
            if first_movement_wall_hit(start,q,radius,obstacles,True)[1] is not None:continue
            progress=depth-_hazard_depth68(q,hazards)
            if progress<=2:continue
            score=progress*4-.22*start.distance_to(q)+min(100.,_edge_distance68(q))*.45
            if enemy is not None:score+=min(250.,q.distance_to(enemy.pos))*.12
            if score>best_score:best,best_score=q,score
    if best is None:
        # A wall may block every radial exit. Permit a tangent step or a route
        # around the wall; pick one stable waypoint instead of retrying zero motion.
        for angle in range(0,360,30):
            q=move_circle(start,pygame.Vector2(85,0).rotate(angle),radius,obstacles)
            moved=start.distance_to(q)
            if moved<12 or storm_contains73(q):continue
            progress=depth-_hazard_depth68(q,hazards)
            score=progress*4+moved*.35+min(100.,_edge_distance68(q))*.3
            if enemy is not None:score+=min(250.,q.distance_to(enemy.pos))*.08
            if score>best_score:best,best_score=q,score
    if best is not None:bot._candy_escape_cache68=(key,_tick68+12,best.copy())
    return best

def cover68(bot,enemy,obstacles):
    """Reachable retreat destinations, with a separate corner/stall exit phase."""
    if enemy is None:return None
    radius=movement_radius(bot);start=bot.pos
    history=getattr(bot,'_flee_history68',None)
    if history is None:history=bot._flee_history68=deque(maxlen=5)
    goal=getattr(bot,'_flee_goal68',None);until=getattr(bot,'_flee_until68',-1)
    probe=getattr(bot,'_flee_probe68',None);stuck=False
    if probe is None:bot._flee_probe68=(start.copy(),_tick68)
    elif _tick68-probe[1]>=36:
        stuck=start.distance_squared_to(probe[0])<7**2
        bot._flee_probe68=(start.copy(),_tick68)
    dx,dy=_corner_pressure68(start)
    corner=dx<115 and dy<115
    if corner or stuck:bot._flee_exit68=True
    elif dx>155 or dy>155:
        if not stuck:bot._flee_exit68=False
    exiting=getattr(bot,'_flee_exit68',False)
    reached=goal is not None and start.distance_squared_to(goal)<=25**2
    # If a cached retreat led into a corner, abandon it immediately.
    goal_exits=goal is not None and _corner_distance68(goal)>_corner_distance68(start)+25
    if goal is not None and not stuck and not reached and _tick68<until and (not exiting or goal_exits):
        if valid_position(goal,radius,obstacles) and not storm_contains73(goal):return goal
    if goal is not None:history.append((_nearest_edge68(goal),goal.copy()))
    if stuck:history.append((_nearest_edge68(start),start.copy()))
    away=direction(enemy.pos,start);candidates=[]
    for angle in range(0,360,30):
        d=pygame.Vector2(1,0).rotate(angle)
        for length in ((65,135,225) if exiting else (125,205,295)):candidates.append(start+d*length)
    if not exiting:
        candidates.extend(pygame.Vector2(ARENA.left+ARENA.w*x,ARENA.top+ARENA.h*y) for x in (.22,.5,.78) for y in (.22,.5,.78))
    enemies=[e for e in active_fighters if e.alive and e.team!=bot.team and visible_to(bot,e)]
    if enemy not in enemies:enemies.append(enemy)
    bushes=bush_rects(obstacles);hazards=tuple(_candy_hazards68(bot,getattr(bot,'_tactic_shots68',())))
    best=None;best_score=-1e18;fallback=None;fallback_score=-1e18
    for candidate in candidates:
        q=bounded_point(candidate,radius+3)
        if start.distance_squared_to(q)<25**2 or not valid_position(q,radius,obstacles) or storm_contains73(q):continue
        edge=_edge_distance68(q);corner_gain=_corner_distance68(q)-_corner_distance68(start)
        direct=first_movement_wall_hit(start,q,radius,obstacles,True)[1] is None
        nearest=min(q.distance_to(e.pos) for e in enemies)
        score=min(400.,nearest)*1.15+min(250.,q.distance_to(enemy.pos))*.28
        score+=95 if wall_blocks(enemy.pos,q,obstacles) else 0
        score+=30 if any(rect.collidepoint(q) for rect in bushes) else 0
        score-=max(0.,110-edge)*2.3+_hazard_depth68(q,hazards)*4
        score-=max(0.,165-_corner_distance68(q))*2.7
        score-=sum(100 for _,old in history if q.distance_squared_to(old)<90**2)
        score+=25*direction(start,q).dot(away)-.12*start.distance_to(q)
        if exiting:score+=corner_gain*1.65+min(120.,edge)*.45
        if direct:
            # Escape can slide along one edge; do not require running into the pursuer toward center.
            if exiting and corner and corner_gain<=15:score-=250
            if score>best_score:best,best_score=q,score
        elif not exiting and score-120>fallback_score:fallback,fallback_score=q,score-120
    if fallback is not None and (best is None or fallback_score>best_score):best=fallback
    if best is None:
        # In a narrow passage, probe short legal steps instead of aiming at a blocked corner.
        for angle in range(0,360,45):
            q=move_circle(start,pygame.Vector2(45,0).rotate(angle),radius,obstacles)
            if q.distance_squared_to(start)<8**2 or storm_contains73(q):continue
            score=_corner_distance68(q)+min(e.pos.distance_to(q) for e in enemies)*.6
            if score>best_score:best,best_score=q,score
    if best is None:return None
    bot._flee_goal68=best.copy();bot._flee_until68=_tick68+(60 if exiting else 90)
    bot.ai_path.clear();bot.ai_path_timer=0.;bot._direct_due68=-1
    return best

def opportunistic_attack(bot,fighters,bears,obstacles,shots,enemy):
    if not normal_attack_ready(bot):return
    def can_hit(e):
        return e is not None and e.alive and e.team!=bot.team and visible_to(bot,e) and distance(bot.pos,e.pos)<=bot.attack_range+e.radius and (bot.name in ('더그','발리','시리우스') or not wall_blocks(bot.pos,e.pos,obstacles))
    if not can_hit(enemy):
        enemy=min((e for e in (*fighters,*bears) if can_hit(e)),key=lambda e:bot.pos.distance_squared_to(e.pos),default=None)
    if enemy is not None:bot.attack(lead68(bot,enemy),shots,fighters,bears)

def storm_combat(bot,fighters,bears,dt,obstacles,shots,enemy):
    if bot.name=='더그':ai_doug(bot,fighters,bears,dt,obstacles,shots)
    elif bot.name=='시리우스':ai_sirius(bot,fighters,bears,dt,obstacles,shots)
    elif bot.name=='스타 노바':ai_nova_combat(bot,fighters,bears,dt,obstacles,shots)
    elif bot.name=='체스터':ai_chester(bot,fighters,bears,dt,obstacles,shots)
    elif bot.name in ('서지','데미안'):ai_new127(bot,fighters,bears,dt,obstacles,shots)
    elif bot.name=='스파크':ai_volt(bot,fighters,bears,dt,obstacles,shots)
    else:ai_advanced_specialists(bot,fighters,bears,dt,obstacles,shots)
    opportunistic_attack(bot,fighters,bears,obstacles,shots,enemy)

def combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy):
    prior=getattr(bot,'_storm_steering',False);bot._storm_steering=True
    try:return storm_combat(bot,fighters,bears,dt,obstacles,shots,enemy)
    finally:bot._storm_steering=prior

def bot_emergency68(bot,fighters,bears,dt,obstacles,shots):
    global _ai_running68
    if blocked63(bot) or bot.knockback_timer>0 or bot.dash_timer>0 or getattr(bot,'mortis_left',0)>0 or getattr(bot,'mina_dash_left',0)>0 or getattr(bot,'nova_dash_left',0)>0 or (active_ball is not None and active_ball.owner is bot):return False
    enemy=get_target(bot,fighters,bears);bot._tactic_shots68=shots
    safe=storm_escape73(bot,obstacles) if storm_contains73(bot.pos) else None
    if safe is None:safe=candy_escape68(bot,shots,obstacles,enemy)
    corner=all(d<115 for d in _corner_pressure68(bot.pos))
    exiting=getattr(bot,'_flee_exit68',False) and all(d<155 for d in _corner_pressure68(bot.pos))
    if safe is None and enemy is not None and bot.hp<bot.max_hp*.35 and (corner or exiting):
        bot._retreat68=True
        safe=cover68(bot,enemy,obstacles)
    if safe is None:return False
    previous=_ai_running68;_ai_running68=True
    try:
        bot_move_toward(bot,safe,dt,obstacles)
        combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
    finally:_ai_running68=previous
    return True

def ai_tactical_combat(bot,fighters,bears,dt,obstacles,shots):
    global _ai_running68
    if not bot.alive or bot.stun_timer>0 or bot.jump_timer>0 or getattr(bot,'lift_timer',0)>0:return
    if bot.name=='메그' and bot.meg_pending:return
    if bot.name=='메그' and not bot.meg_mech and bot.super_charge>=100 and not meg_cc(bot):
        bot.use_super(bot.pos,shots,fighters,bears)
        if bot.super_charge<100 or bot.meg_pending or bot.meg_mech:return
    if bot.knockback_timer>0 or getattr(bot,'mortis_left',0)>0 or getattr(bot,'mina_dash_left',0)>0 or bot.dash_timer>0:
        return ai_advanced_specialists(bot,fighters,bears,dt,obstacles,shots)
    _ai_running68=True
    try:
        enemy=get_target(bot,fighters,bears);bot._tactic_shots68=shots
        safe=storm_escape73(bot,obstacles) if storm_contains73(bot.pos) else None
        if safe is None:safe=candy_escape68(bot,shots,obstacles,enemy)
        if safe is not None:
            # Every mode must keep fighting while escaping the poison zone.
            bot_move_toward(bot,safe,dt,obstacles)
            return combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
        if active_mode in SHOWDOWN_MODES and storm_state['rings']>=min(ARENA.w,ARENA.h)//(2*TILE)-2:
            return storm_combat(bot,fighters,bears,dt,obstacles,shots,enemy)
        if normal_attack_ready(bot) and (enemy is None or bot.pos.distance_squared_to(enemy.pos)>bot.attack_range**2 or wall_blocks(bot.pos,enemy.pos,obstacles)):
            device=min((d for d in enemy_devices(bot.team) if not (isinstance(d,ChesterTrap) and d.hidden()) and area_contains(bot.pos,bot.attack_range,d.pos,d.radius) and (bot.name in ('더그','발리','시리우스') or not wall_blocks(bot.pos,d.pos,obstacles))),key=lambda d:bot.pos.distance_squared_to(d.pos),default=None)
            if device is not None:
                bot.attack(device.pos,shots,fighters,bears);return
        if _tick68>=getattr(bot,'_tactic_due68',-1):
            interval=(24,9,5)[difficulty]
            phase=(fighters.index(bot) % interval) if not hasattr(bot,'_tactic_due68') else 0
            bot._tactic_due68=_tick68+interval+phase
            bot._dodge68=threat68(bot,shots,obstacles) if difficulty else None
            bot._retreat68=bool(enemy and difficulty and (bot.hp<bot.max_hp*((.64 if difficulty==2 else .58) if getattr(bot,'_retreat68',False) else (.34 if difficulty==2 else .28)) or (bot.ammo<=0 and bot.hp<bot.max_hp*.75)))
            bot._cover68=cover68(bot,enemy,obstacles) if bot._retreat68 else None
        # Controlled strafing is lower priority than dodging/retreating.
        dodge=getattr(bot,'_dodge68',None)
        if dodge is None and enemy is not None and difficulty and not getattr(bot,'_retreat68',False) and not is_floating(bot):
            close_enough=bot.pos.distance_squared_to(enemy.pos)<(bot.attack_range*.9)**2
            ranged=bot.name not in ('모티스','엘 프리모','에드거','미나','데미안')
            if close_enough and bot.pos.distance_squared_to(enemy.pos)>(bot.attack_range*.5)**2 and ranged and bot.ammo>0 and not wall_blocks(bot.pos,enemy.pos,obstacles):
                if _tick68>=getattr(bot,'_strafe_due68',-1):
                    bot._strafe_sign68=-getattr(bot,'_strafe_sign68',1 if bot.team%2==0 else -1)
                    bot._strafe_due68=_tick68+84
                side=direction(bot.pos,enemy.pos).rotate(90*getattr(bot,'_strafe_sign68',1))
                q=move_circle(bot.pos,side*45,movement_radius(bot),obstacles)
                if q.distance_squared_to(bot.pos)<20**2 or storm_contains73(q):side=-side
                q=safe_approach125(bot,bot.pos+side*65,obstacles)
                if q.distance_squared_to(bot.pos)>4:
                    v=direction(bot.pos,q);bot.move(v.x,v.y,dt,obstacles)
                return combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
        dodge=getattr(bot,'_dodge68',None)
        if dodge is not None:
            if dodge.length_squared()>1e-8:bot.move(dodge.x,dodge.y,dt,obstacles)
            return combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
        if enemy is not None and getattr(bot,'_retreat68',False):
            q=getattr(bot,'_cover68',None)
            if q is not None:bot_move_toward(bot,q,dt,obstacles)
            if bot.name=='스타 노바' and bot.gadget_choice==0 and bot.gadget_cd<=0:bot.use_gadget(bot.pos,bears,fighters)
            if bot.name in ('파이퍼','에드거','미나') and bot.gadget_cd<=0:
                if (bot.name=='파이퍼' and bot.gadget_choice==0) or (bot.name=='에드거' and bot.gadget_choice==1) or (bot.name=='미나' and bot.gadget_choice==0):bot.use_gadget(enemy.pos,bears,fighters)
            if bot.name=='파이퍼' and bot.super_charge>=100 and q is not None and distance(bot.pos,enemy.pos)<110:bot.use_super(q,shots,fighters,bears)
            if not recovery_safe120(bot,enemy,obstacles):combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
            return
        if not is_floating(bot):
            support=TeamSupport.destination(bot,fighters,enemy,obstacles)
            if support is not None and (enemy is None or bot.pos.distance_squared_to(enemy.pos)>bot.attack_range**2):
                bot_move_toward(bot,support,dt,obstacles);return
        if difficulty and team_spacing120(bot,fighters,enemy,obstacles,dt):
            return combat_without_steering(bot,fighters,bears,dt,obstacles,shots,enemy)
        if bot.name in ('서지','데미안'):return ai_new127(bot,fighters,bears,dt,obstacles,shots)
        if bot.name=='스파크':return ai_volt(bot,fighters,bears,dt,obstacles,shots)
        if bot.name=='더그':return ai_doug(bot,fighters,bears,dt,obstacles,shots)
        if bot.name=='시리우스':return ai_sirius(bot,fighters,bears,dt,obstacles,shots)
        if bot.name=='스타 노바':return ai_nova_combat(bot,fighters,bears,dt,obstacles,shots)
        if bot.name=='체스터':return ai_chester(bot,fighters,bears,dt,obstacles,shots)
        return ai_advanced_specialists(bot,fighters,bears,dt,obstacles,shots)
    finally:_ai_running68=False
# Cached high-contrast combat artwork and short, bounded hit particles.

# ===== src/graphics/hit_fx.py =====
@lru_cache(maxsize=192)
@cache_render_asset134
def shot_sprite68(name,color,radius,angle,super_attack):
    r=max(3,min(42,radius));size=max(32,2*r+22);img=pygame.Surface((size,size),pygame.SRCALPHA);c=size//2
    d=pygame.Vector2(1,0).rotate(angle*22.5);side=pygame.Vector2(-d.y,d.x);p=pygame.Vector2(c,c)
    if name=='스파크':
        draw134.polygon(img,(29,49,76),[p+d*(r+3),p+side*(r+2),p-d*(r+10),p-side*(r+2)])
        draw134.polygon(img,color,[p+d*r,p+side*r*.7,p-d*(r+7),p-side*r*.7])
        draw134.lines(img,(238,255,255),False,[p-d*r,p+side*r*.25,p+d*r*.4],2)
    elif name=='보':
        draw134.line(img,(255,197,89),p-d*min(c-2,26),p-d*8,3)
        draw134.line(img,(64,43,36),p-d*15,p+d*10,7);draw134.line(img,color,p-d*15,p+d*10,4)
        draw134.polygon(img,(255,238,155),[p+d*15,p+d*5+side*5,p+d*5-side*5])
    elif name=='니타':
        for i in (-1,0,1):
            q=p+side*i*r*.52;draw134.ellipse(img,(98,42,58),(q.x-r*.48,q.y-r*.48,r*.96,r*.96));draw134.circle(img,color,q,max(3,round(r*.40)),3)
        draw134.line(img,(255,239,210),p-d*r*.42,p+d*r*.42,3)
    elif name=='모티스':
        wing=math.sin(angle*.7)*.12+.86
        draw134.polygon(img,(66,36,111),[p+d*r*.55,p+d*r*.35+side*r*wing,p-d*r*.7+side*r*.9,p-d*r*.2+side*r*.33,p-d*r*.55,p-d*r*.2-side*r*.33,p-d*r*.7-side*r*.9,p+d*r*.35-side*r*wing])
        draw134.polygon(img,color,[p+d*r*.55,p+side*r*.65,p-d*r*.45+side*r*.7,p-d*r*.15,p-d*r*.45-side*r*.7,p-side*r*.65])
        for sign in (-1,1):draw134.circle(img,(255,218,235),p+d*4+side*sign*5,3)
    else:
        draw134.line(img,(68,45,49),p-d*(r+8),p+d*r*.6,max(5,r*2));draw134.line(img,color,p-d*(r+5),p+d*r*.5,max(3,r*2-3));draw134.circle(img,(255,250,205),p+d*r*.45,max(2,r//2))
    return img
class HitFX68:
    def __init__(self,pos,color,death=False):
        self.pos=pygame.Vector2(pos);self.color=color;self.death=death;self.radius=55 if death else 28;self.max_life=.38 if death else .17;self.life=self.max_life
    update=Effect.update
    def draw(self):
        u=clamp(1-self.life/self.max_life,0.,1.);r=(10+u*38) if self.death else (5+u*20)
        c=tuple(round(x*(1-.35*u)) for x in self.color);n=8 if self.death and graphics_level==2 else 6 if graphics_level==2 else 4
        for i in range(n):
            d=pygame.Vector2(1,0).rotate(i*360/n+22);p=self.pos+d*r
            smooth_draw132.line(screen,c,p-d*max(1,7*(1-u)),p,max(1,round(4*(1-u))))
        if self.death or graphics_level==2:smooth_draw132.circle(screen,c,self.pos,round(r),max(1,round(4*(1-u))))
def hit_fx68(f,actual,was):
    if not was or graphics_level==0 or len(current_effects)>=160:return
    death=not f.alive;now=pygame.time.get_ticks()
    if death or (actual>=1 and now>=getattr(f,'_hitfx_due68',0)):
        f._hitfx_due68=now+85
        current_effects.append(HitFX68(f.pos,(255,208,131) if death else (255,244,211),death))
# Meg: shared timers, two forms, swept attacks and cached HD artwork.

# ===== src/brawlers/meg_support.py =====
ROLES['메그']='탱커'
GADGETS['메그']=[('급속 충전','메카와 주변 아군을 매초 518 회복, 7초'),('용도 변경','메카 발사 1,600 피해, 본체 전환 후 6초간 궁극기 충전')]
STAR_NAMES['메그']=('힘의 장','작별 선물');STAR_DESCRIPTIONS['메그']=('메카 파괴 시 5초간 피해 감소 30%','강철 팔뚝 명중당 1,200 HP 회복')
BUFFIES['메그']=('회복 1초 연장','화염 경로: 매초 480 피해, 3초','5초간 이동 속도 +20%','명중한 브롤러의 탄약 1개 탈취')
MEG_HEAL_R=120.;MEG_LAND_R=90.;MEG_THROW_R=219.9;MEG_THROW_SPEED=300.;MEG_TRAIL_R=15.
def meg_form(f,mech):
    f.meg_mech=mech;f.radius=23 if mech else 15;f.max_hp=(7400 if mech else 4800)+400*f.cubes
    f.base_damage=300 if mech else 600;f.damage=f.base_damage;f.speed=75. if mech else 85.5
    f.attack_range=219.9 if mech else 270.;f.hp=f.max_hp if mech else min(f.max_hp,max(1.,f.meg_saved_hp+400*(f.cubes-f.meg_saved_cubes)))
    f.ammo=ammo_capacity(f);f.reload_timer=0.;f.attack_cooldown=0.;f.meg_pending=None;f.meg_burst.clear();f.meg_heal=0;f.meg_charge=0.;f.meg_force=0.;f.super_charge=0.
    if is_shadow(f):
        f.max_hp=(7400 if mech else 4800)*f.shadow_hp_scale;f.hp=f.max_hp;f.meg_saved_hp=4800*f.shadow_hp_scale
    elif getattr(f,"big_brawler",False):
        f.max_hp=big_health(7400 if mech else 4800,400*f.cubes);f.radius*=2;f.hp=f.max_hp if mech else min(f.max_hp,max(1.,f.meg_saved_hp+CUBE_HP*(f.cubes-f.meg_saved_cubes)))
def reset_meg(f):
    f.meg_saved_hp=big_health(4800) if getattr(f,"big_brawler",False) else 4800.;f.meg_saved_cubes=0;f.meg_burst=[];f.meg_pending=None;f.meg_heal=0;f.meg_heal_tick=0.;f.meg_force=0.;f.meg_charge=0.
    alive=f.alive;meg_form(f,True)
    if not alive:f.hp=0.
def meg_reload(f):
    scale=BIG_RELOAD if getattr(f,"big_brawler",False) else 1.
    if f.name=='스타 노바' and getattr(f,'nova_form_timer',0)>0:return scale*(.1 if hyper_on(f) else .7)
    return scale*(1.3 if f.name=='메그' and not f.meg_mech else RELOAD.get(f.name,1.))
def meg_break(f,attacker=None,voluntary=False):
    meg_form(f,False);f.heal_delay=3.;add_effect(f.pos,42,(255,199,85),.35,4)
    if not voluntary:
        if f.star==0:f.meg_force=5.;f.speed=102.6
        if attacker is not None and attacker is not f:
            f.knockback_vector=direction(attacker.pos,f.pos);f.knockback_speed=300.;f.knockback_timer=.16
        else:f.knockback_vector=-getattr(f,'facing5',pygame.Vector2(1,0));f.knockback_speed=300.;f.knockback_timer=.16
    else:f.meg_charge=6.
def meg_cc(f):return blocked63(f) or f.knockback_timer>0 or f.root_timer>0
def meg_targets(team,fighters,bears):
    return (e for e in (*fighters,*bears) if e.alive and e.team!=team and not getattr(e,'lift_timer',0) and not getattr(e,'jump_timer',0) and not getattr(e,'jump_landing_pending',False))
def meg_impact(owner,p,r,damage,fighters,bears,slow=False,push=False,obstacles=None):
    damage_devices_area(owner,p,r,damage,obstacles)
    for e in meg_targets(owner.team,fighters,bears):
        if not area_contains(p,r,e.pos,e.radius) or (obstacles is not None and wall_blocks(p,e.pos,obstacles)):continue
        actual=e.hurt(damage,owner)
        if actual<=0:continue
        if e.alive and not cc_immune63(e):
            if slow:e.slow_timer=max(getattr(e,'slow_timer',0),1.);e.slow_factor=.5
            if push:e.knockback_vector=direction(p,e.pos);e.knockback_speed=360.;e.knockback_timer=1/6
    for o in active_objectives:
        if objective_area_contains(p,r,o) and (obstacles is None or not wall_blocks(p,o['pos'],obstacles)):area_objective(owner,o,damage)
# Limited homing: forward cone, gradual steering, capped deviation from launch.
class HomingComponent:
    RANGE=120.; CONE=45.; TURN=240.; LIMIT=45.
    @classmethod
    def steer(cls,shot,dt,targets,obstacles,through_walls=False):
        heading=shot.vel.normalize()
        def eligible(e):
            delta=e.pos-shot.pos;d2=delta.length_squared()
            return e.alive and 1e-8<d2<=cls.RANGE**2 and heading.dot(delta.normalize())>=math.cos(math.radians(cls.CONE)) and (through_walls or not wall_blocks(shot.pos,e.pos,obstacles))
        target=getattr(shot,'homing_target',None)
        if target is None or not eligible(target):
            target=min((e for e in targets if eligible(e)),key=lambda e:shot.pos.distance_squared_to(e.pos),default=None)
            shot.homing_target=target
        if target is None:return shot.vel
        desired=direction(shot.pos,target.pos)
        angle=(heading.angle_to(desired)+180)%360-180
        turned=(shot.launch_heading.angle_to(heading)+180)%360-180
        delta=clamp(turned+clamp(angle,-cls.TURN*dt,cls.TURN*dt),-cls.LIMIT,cls.LIMIT)-turned
        return shot.vel.rotate(delta)
MEG_HOME_RANGE=HomingComponent.RANGE;MEG_HOME_CONE=HomingComponent.CONE;MEG_HOME_TURN=HomingComponent.TURN;MEG_HOME_LIMIT=HomingComponent.LIMIT
def meg_steer(shot,dt,obstacles,fighters,bears):
    return HomingComponent.steer(shot,dt,meg_targets(shot.team,fighters,bears),obstacles)
class MegShot:
    def __init__(self,owner,heading,mech,boost,damage,side=0,throw=False):
        self.owner=owner;self.team=owner.team;self.throw=throw;self.homing=boost and not mech and not throw;self.explode=boost and mech and not throw;self.charge=0 if throw else 2.703 if mech else 13.5
        self.damage=damage;self.radius=20. if throw else 5. if mech else 15.;self.speed=MEG_THROW_SPEED if throw else 450. if mech else 400.;self.left=MEG_THROW_R if throw else 219.9 if mech else 270.
        self.pos=owner.pos+(side if isinstance(side,pygame.Vector2) else pygame.Vector2(-heading.y,heading.x)*side);self.vel=heading*self.speed;self.launch_heading=heading.copy();self.life=self.left/self.speed;self.seen=set();self.start=self.pos.copy();self.trail=0.;self.tick=0.;self.color=(202,125,255) if boost else (255,188,65) if mech else (107,229,255)
        if not throw:CombatVisuals.flash(self.pos,heading,self.color,'muzzle')
    def update(self,dt,obstacles,fighters,bears):
        if self.trail>0:
            self.trail=max(0.,self.trail-dt);self.tick-=dt
            if self.tick<=1e-8:
                self.tick+=1.;a=self.start;b=self.pos;v=b-a;den=v.length_squared()
                for e in meg_targets(self.team,fighters,bears):
                    q=a+v*clamp((e.pos-a).dot(v)/den,0,1) if den else a
                    if area_contains(q,MEG_TRAIL_R,e.pos,e.radius):e.hurt(480,self.owner)
                for o in active_objectives:
                    q=a+v*clamp((o['pos']-a).dot(v)/den,0,1) if den else a
                    if objective_area_contains(q,MEG_TRAIL_R,o):area_objective(self.owner,o,480)
            self.life=self.trail;return self.trail>1e-8
        if self.homing:
            self.vel=meg_steer(self,dt,obstacles,fighters,bears)
        a=self.pos;b=a+self.vel*(min(self.left,self.speed*dt)/self.speed);step=a.distance_to(b)
        wall_t,wall=first_wall_hit(a,b,self.radius,obstacles);limit=1. if wall_t is None else wall_t;blocked=wall is not None
        if not self.throw:
            t=windmill_entry(self.team,a,b,self.radius,active_windmills(fighters))
            if t is not None and t<=limit:add_effect(a+(b-a)*t,18,(147,246,230),.18,2);return False
        events=[]
        for e in meg_targets(self.team,fighters,bears):
            if e in self.seen:continue
            r=self.radius+e.radius
            if not (min(a.x,b.x)-r<=e.pos.x<=max(a.x,b.x)+r and min(a.y,b.y)-r<=e.pos.y<=max(a.y,b.y)+r):continue
            t=segment_circle_entry(a,b,e.pos.x,e.pos.y,r)
            if t is not None and t<=limit:events.append((t,0,e))
        for o in active_objectives:
            if id(o) in self.seen or o.get('hp',0)<=0 or o.get('team')==self.team:continue
            t=objective_entry(a,b,o,self.radius)
            if t is not None and t<=limit:events.append((t,1,o))
        for e in current_totems:
            if not e.alive or e.team==self.team or e in self.seen:continue
            t=device_entry127(a,b,e,self.radius)
            if t is not None and t<=limit:events.append((t,2,e))
        for t,k,e in sorted(events,key=lambda x:x[0]):
            if k==0:
                if not self.throw and getattr(e,'deflect',0)>0:e.charge_super(5);return False
                self.seen.add(e)
                if e.hurt(self.damage,self.owner)>0 and self.charge:normal_charge(self.owner,self.charge)
            elif k==1:self.seen.add(id(e));area_objective(self.owner,e,self.damage)
            else:self.seen.add(e);e.hurt(self.damage,self.owner)
            if not self.throw:limit=t;blocked=True;break
        self.pos=a+(b-a)*limit;self.left=max(0.,self.left-step*limit);self.life=self.left/self.speed
        done=blocked or self.left<=1e-8 or not ARENA.collidepoint(self.pos)
        if done and self.explode:
            meg_impact(self.owner,self.pos,30.,400.,fighters,bears,obstacles=obstacles);add_effect(self.pos,30,PURPLE,.24,3)
        if done and self.throw:self.trail=3.;self.life=3.;self.tick=1.;self.vel=pygame.Vector2();return True
        return not done
    def draw(self):
        if self.throw:
            if self.trail>0 or self.start.distance_squared_to(self.pos)>1:
                smooth_draw132.line(screen,(124,55,35),self.start,self.pos,30);smooth_draw132.line(screen,(245,126,38),self.start,self.pos,18);smooth_draw132.line(screen,(255,198,73),self.start,self.pos,6)
            if self.trail<=0:
                img=character_sprite('메그',1,0,False,False);screen.blit(img,img.get_rect(center=self.pos))
        else:
            d=self.vel.normalize();CombatVisuals.comet(self.pos,d,self.color,23,max(4,round(self.radius*.65)))
# The common update pipeline calls this only for Meg; accepted attacks have snapshot stats.
def meg_fire(f,shots,dt):
    remain=[]
    for delay,rays,mech,boost,damage in f.meg_burst:
        delay-=dt
        if delay<=1e-8:shots.extend(MegShot(f,d,mech,boost,damage,side) for d,side in rays)
        else:remain.append((delay,rays,mech,boost,damage))
    f.meg_burst=remain
def meg_tick(f,dt,shots):
    if not f.alive:return
    f.meg_force=max(0.,f.meg_force-dt);f.speed=(75. if f.meg_mech else 85.5*(1.2 if f.meg_force>1e-8 else 1.))*(1.15 if is_shadow(f) and f.shadow_owner.star==0 else 1.)
    if f.meg_charge>0:
        step=min(dt,f.meg_charge);f.meg_charge=max(0.,f.meg_charge-step);f.super_charge=min(100.,f.super_charge+step*100/6*charge_scale(f))
        if f.meg_charge<=1e-8:f.meg_charge=0.
    if f.meg_heal>0:
        f.meg_heal_tick-=dt
        if f.meg_heal_tick<=1e-8:
            f.meg_heal_tick+=1.;f.meg_heal-=1
            for a in dict.fromkeys((f,*active_fighters,*active_bears)):
                if a is f or (a.alive and a.team==f.team and area_contains(f.pos,MEG_HEAL_R,a.pos)):
                    heal_fighter(a,518,source=f)
    if f.meg_pending:
        delay,kind,d,boost,damage,fs,bs=f.meg_pending
        if meg_cc(f):f.meg_pending=None
        elif delay-dt<=1e-8:
            f.meg_pending=None
            if kind=='mount':
                q=recover_actor_position(f.pos,ACTOR_MOVE_RADIUS,current_obstacles)
                if valid_position(q,ACTOR_MOVE_RADIUS,current_obstacles):
                    f.meg_saved_hp=f.hp;f.meg_saved_cubes=f.cubes;f.pos=q;meg_form(f,True);meg_impact(f,f.pos,MEG_LAND_R,damage,fs,bs,slow=boost,push=True,obstacles=current_obstacles);add_effect(f.pos,MEG_LAND_R,PURPLE if boost else YELLOW,.4,5)
            else:
                reach=199.8 if boost else 129.9;cos75=math.cos(math.radians(75))
                def within(p,r):
                    v=p-f.pos;dist=v.length();return dist<=reach+r and (dist<=r or d.dot(v)>=cos75*dist) and not wall_blocks(f.pos,p,current_obstacles)
                for e in meg_targets(f.team,fs,bs):
                    if within(e.pos,e.radius) and e.hurt(damage,f)>0:
                        f.charge_super(21.25)
                        if f.star==1:
                            heal_fighter(f,1200)
                            if isinstance(e,Fighter) and e.name in NAMES and e.ammo>0:e.ammo-=1;f.ammo=min(ammo_capacity(f),f.ammo+1)
                for o in active_objectives:
                    if within(o['pos'],o['r']):area_objective(f,o,damage)
                for device in enemy_devices(f.team):
                    if within(device.pos,device.radius):device.hurt(damage,f)
                if len(current_effects)<160:current_effects.append(MegSwing(f.pos,d,reach,boost))
        else:f.meg_pending=(delay-dt,kind,d,boost,damage,fs,bs)
    if shots is not None and f.meg_burst:
        if blocked63(f):f.meg_burst.clear()
        else:meg_fire(f,shots,dt)
class MegSwing(Effect):
    def __init__(self,p,d,r,boost):super().__init__(p,r,PURPLE if boost else (255,201,75),.22,6);self.d=d
    def draw(self):
        CombatVisuals.sweep(self.pos,self.d,self.radius,75,self.color,self.life/self.max_life,metal=True)
MEG_SPREAD=9.0  # separation of the two rays from EACH arm
MEG_VOLLEY_DURATION=.8  # first to fourth volley: 0.8s
MEG_VOLLEY_PERIOD=MEG_VOLLEY_DURATION/3

def meg_mech_rays(d):
    side=pygame.Vector2(-d.y,d.x)
    return tuple((d.rotate(a),side*offset) for offset in (-12,12) for a in (-MEG_SPREAD/2,MEG_SPREAD/2))

def meg_attack(f,target,shots):
    if not normal_attack_ready(f) or f.meg_pending or f.meg_burst:return
    mech=f.meg_mech;boost=hyper_on(f);d=direction(f.pos,target);damage=f.damage*hyper_damage(f)
    count=4 if mech else 3 if boost else 2;period=MEG_VOLLEY_PERIOD if mech else .10
    f.ammo-=1;f.attack_cooldown=MEG_VOLLEY_DURATION if mech else count*period;f.heal_delay=3.;f.reveal=1.5;animate(f,target)
    rays=meg_mech_rays(d) if mech else ((d,0),)
    shots.extend(MegShot(f,v,mech,boost,damage,side) for v,side in rays)
    f.meg_burst.extend((period*i,rays,mech,boost,damage) for i in range(1,count))
def meg_super(f,target,fighters,bears):
    if meg_cc(f) or f.super_charge<100 or f.meg_pending:return
    boost=hyper_on(f);f.super_charge=0.;f.heal_delay=3.;f.reveal=1.5;animate(f,target,True)
    f.meg_pending=(.2 if f.meg_mech else 1.,'swing' if f.meg_mech else 'mount',direction(f.pos,target),boost,(3400 if f.meg_mech else 3000)*(1 if active_mode in SHOWDOWN_MODES else 1+.1*f.cubes)*hyper_damage(f),fighters,bears)
def meg_gadget(f,target):
    if not f.meg_mech or meg_cc(f) or f.gadget_cd>0 or f.meg_pending:return
    if f.gadget_choice==0:f.meg_heal=8;f.meg_heal_tick=1.;add_effect(f.pos,MEG_HEAL_R,(104,245,143),.4,3)
    else:
        shot=MegShot(f,direction(f.pos,target),True,False,1600,throw=True);current_new_shots.append(shot);meg_break(f,voluntary=True)
    f.gadget_cd=gadget_cooldown(f)
def meg_ai(f,fs,bs,dt,obs,shots):
    if f.meg_pending:return
    if not f.meg_mech and f.super_charge>=100 and not meg_cc(f):
        f.use_super(f.pos,shots,fs,bs)
        if f.super_charge<100 or f.meg_pending or f.meg_mech:return
    e=get_target(f,fs,bs)
    if e is None:return ai_ranged_specialists(f,fs,bs,dt,obs,shots)
    dist=distance(f.pos,e.pos);clear=not wall_blocks(f.pos,e.pos,obs)
    if f.meg_mech and f.gadget_cd<=0 and ((f.gadget_choice==0 and f.hp<f.max_hp*.7) or (f.gadget_choice==1 and f.hp<f.max_hp*.2 and clear)):
        f.use_gadget(e.pos,bs,fs)
    if f.meg_mech and f.super_charge>=100 and clear and dist<(199.8 if hyper_on(f) else 129.9):f.use_super(e.pos,shots,fs,bs)
    desired=145 if f.meg_mech else 225
    if not clear or dist>desired+15:bot_move_toward(f,e.pos,dt,obs)
    elif dist<desired-30:bot_move_toward(f,f.pos+direction(e.pos,f.pos)*100,dt,obs)
    if clear and dist<=f.attack_range+10 and random.random()<dt*(1.2,7,45)[difficulty]:f.attack(lead68(f,e),shots,fs,bs)
# Draw both forms directly at 4x resolution; downscaled frames use existing caches.
def meg_art(name,facing,step,flash,translucent):
    s=pygame.Surface((256,256),pygame.SRCALPHA);dark=(35,36,49);yellow=(249,185,44);orange=(211,104,42);metal=(96,124,145);cyan=(104,235,255);skin=(187,114,76)
    def box(r,c,rad=4):
        hd_draw.rect(s,dark,r,border_radius=rad);hd_draw.rect(s,c,(r[0]+2,r[1]+2,r[2]-4,r[3]-4),border_radius=max(1,rad-1))
    def oval(r,c):
        hd_draw.ellipse(s,dark,r);hd_draw.ellipse(s,c,(r[0]+2,r[1]+2,r[2]-4,r[3]-4))
    if name=='메그':
        box((10,44+step,19,16),metal);box((35,44-step,19,16),metal)
        box((9,17,46,34),yellow,9);box((17,6,30,25),orange,8);box((21,11,22,14),(46,83,107),5)
        hd_draw.line(s,cyan,(24,17),(40,17),3);box((2,22,17,26),yellow,6);box((45,22,17,26),yellow,6)
        for x in (5,48):box((x,36,11,11),metal,3);hd_draw.circle(s,cyan,(x+5,41),2)
        box((25,34,14,11),metal,3);hd_draw.polygon(s,cyan,[(32,35),(36,39),(32,43),(28,39)])
        hd_draw.line(s,dark,(32,6),(32,2),2);hd_draw.circle(s,orange,(32,2),2)
    else:
        box((22,43+step,10,13),orange);box((34,43-step,10,13),orange);box((22,28,22,20),(53,109,153),6)
        oval((18,13,28,25),skin);oval((16,8,32,19),dark);box((17,13,30,7),yellow,3)
        for x in (25,36):hd_draw.circle(s,(255,248,225),(x,26),3);hd_draw.circle(s,dark,(x+1,26),1)
        oval((13,30,12,14),skin);oval((40,29,11,14),skin);box((42,29,15,10),metal,4);box((51,30,8,7),cyan,2);box((24,38,18,6),yellow,3)
    if facing<0:s=pygame.transform.flip(s,True,False)
    if flash:s.fill((80,80,80,0),special_flags=pygame.BLEND_RGBA_ADD)
    if translucent:s.set_alpha(170)
    return s


# === Star Nova extension ===

# ===== src/brawlers/star_nova_support.py =====
NOVA_DASH_SPEED=230.0  # 2300 game units/s = 230 pixels/s
NOVA_DASH_RANGE=4.33*30
NOVA_BOLT_RANGE=170.1
NOVA_BOLT_RADIUS=34.95
NOVA_BOLT_SPEED=1500.
NOVA_BOLT_OFFSETS=(-10.,10.)
NOVA_ALLY_HEAL=384
NOVA_HEAL_CHARGE_PER_384=5.  # provisional 8.5 ratio, not a newly approved balance value
NOVA_SHOT_INTERVAL=.2
NOVA_SWORD_INTERVAL=.35
ROLES['스타 노바']='서포터'
GADGETS['스타 노바']=[('둥둥 타임','반경 4.33타일 장치를 설치. HP 3,000, 초당 450 감소. 범위 내 아군은 공중 부양: 이동 가능, 공격 불가'),('우정과 정의의 샤이닝 스타','에너지 구체 발사: 사거리 7.33타일, 적·벽 관통, 폭 1.5타일. 적 피해 / 아군 치유. 구체가 사라지기 전 재사용 시 해당 위치로 안전하게 순간이동')]
STAR_NAMES['스타 노바']=('파워 레벨: 최대','미스틱 스타 테크닉')
STAR_DESCRIPTIONS['스타 노바']=('변신 공격 적중 시 피해량 +4%, 최대 +20%','일반 공격이 아군을 384 회복하고 회복량에 비례해 특수 공격 충전')

@lru_cache(maxsize=24)
def starnova_art(name,facing,step,flash,translucent):
    s=pygame.Surface((256,256),pygame.SRCALPHA);o=(34,28,48);skin=(241,196,142);white=(248,249,252);black=(25,23,34)
    hair=(248,220,102) if name=='스타 노바' else (255,242,155)
    cloth=(105,162,255) if name=='스타 노바' else (249,110,196)
    accent=(255,126,198) if name=='스타 노바' else (120,248,255)
    weapon=(252,244,206) if name=='스타 노바 변신' else (255,226,106)
    def rr(r,c,rad=7):
        hd_draw.rect(s,o,r,border_radius=rad);inner=pygame.Rect(r).inflate(-4,-4)
        hd_draw.rect(s,c,inner,border_radius=max(2,rad-2))
    def el(r,c,inner=4):
        hd_draw.ellipse(s,o,r);rr=pygame.Rect(r).inflate(-inner,-inner);hd_draw.ellipse(s,c,rr)
    def poly(pts,c,w=2):
        hd_draw.polygon(s,c,pts);hd_draw.polygon(s,o,pts,w)
    def line(a,b,c,w=4):
        hd_draw.line(s,o,a,b,w+2);hd_draw.line(s,c,a,b,w)
    rr((17,44+step,14,14),(73,63,96),5);rr((33,44-step,14,14),(73,63,96),5)
    rr((18,29,28,19),cloth,8);el((18,10,28,26),skin);el((13,31+step,12,14),skin,3);el((39,31-step,12,14),skin,3)
    poly([(10,16),(14,5),(25,2),(39,2),(50,5),(54,16),(49,25),(41,18),(32,12),(23,18),(15,25)],hair)
    poly([(10,16),(6,30),(11,43),(21,39),(20,25)],hair);poly([(54,16),(58,30),(53,43),(43,39),(44,25)],hair)
    rr((18,31,28,8),accent,4)
    for x in (24,38):
        hd_draw.ellipse(s,o,(x-4,21,8,9));hd_draw.ellipse(s,white,(x-3,22,6,7));hd_draw.circle(s,black,(x+1,26),1)
    hd_draw.arc(s,o,(25,28,12,7),0.12,3.0,2)
    hd_draw.circle(s,accent,(15,13),5);hd_draw.circle(s,accent,(49,13),5)
    if name=='스타 노바':
        poly([(45,31),(58,23),(62,33),(56,47),(42,41)],weapon)
        hd_draw.circle(s,(255,247,191),(56,33),3)
    else:
        rr((15,6,34,5),accent,3);rr((21,35,22,7),weapon,3)
        line((44,34),(60,16),weapon,5);poly([(53,10),(61,15),(58,24),(49,19)],weapon)
        for pts in ([(17,11),(23,7),(29,11),(23,15)],[(35,11),(41,7),(47,11),(41,15)]):poly(pts,(255,241,188),1)
    if facing<0:s=pygame.transform.flip(s,True,False)
    if flash:s.fill((80,80,80,0),special_flags=pygame.BLEND_RGBA_ADD)
    if translucent:s.set_alpha(170)
    return s

def nova_sprite_name(f):return '스타 노바 변신' if getattr(f,'nova_form_timer',0)>0 else '스타 노바'
def reset_star_nova(f):
    f.nova_form_timer=0.;f.nova_damage_bonus=0.;f.nova_orb=None;f.nova_dash_left=0.;f.nova_dash_dir=pygame.Vector2();f.nova_dash_speed=NOVA_DASH_SPEED;f.nova_dash_damage=0.;f.nova_dash_hits=set();f.nova_dash_hyper=False;f.nova_landed=False
    f.nova_device=None;f.nova_pending=None;f.nova_dash_moved=False

def nova_bolt_origin(origin, heading, offset):
    return origin + pygame.Vector2(-heading.y, heading.x)*offset

def heal_super_from_amount(owner,amount):
    if amount>0:owner.charge_super(amount/NOVA_ALLY_HEAL*NOVA_HEAL_CHARGE_PER_384)

class NovaBolt:
    def __init__(self,owner,angle,damage,heal=0,side=0):
        self.owner=owner;self.team=owner.team;heading=pygame.Vector2(math.cos(angle),math.sin(angle));self.pos=nova_bolt_origin(owner.pos,heading,side)
        self.vel=heading*NOVA_BOLT_SPEED;self.damage=damage;self.heal=heal;self.radius=NOVA_BOLT_RADIUS;self.life=NOVA_BOLT_RANGE/NOVA_BOLT_SPEED;self.pierce=True;self.hit_targets=set();self.heal_targets=set();self.color=(255,229,120)
        CombatVisuals.flash(self.pos,self.vel.normalize(),self.color,'star')
    def update(self,dt,obstacles,fighters,bears):
        if self.life<=1e-8:return False
        a=self.pos.copy()
        travel=self.vel*min(dt,self.life);b=a+travel
        wall_t,_=first_wall_hit(a,b,self.radius,obstacles)
        self.pos=b if wall_t is None else a+travel*wall_t
        self.life-=dt
        for target in (*fighters,*bears):
            if not target.alive or target in self.hit_targets:continue
            same=target.team==self.team
            if same and (self.heal<=0 or target is self.owner or target in self.heal_targets):continue
            t=segment_circle_entry(a,b,target.pos.x,target.pos.y,self.radius+target.radius)
            if t is None or (wall_t is not None and t>=wall_t):continue
            if same:
                actual=heal_fighter(target,self.heal,source=self.owner)
                heal_super_from_amount(self.owner,actual);self.heal_targets.add(target)
                add_effect(target.pos,18,(124,244,255),.22,2)
            else:
                if target.hurt(self.damage,self.owner)>0:self.owner.charge_super(10.125)
                self.hit_targets.add(target)
                add_effect(target.pos,15,(255,239,161),.18,2)
        damage_devices_segment(self.owner,a,self.pos,self.radius,self.damage,self.hit_targets)
        return wall_t is None and self.life>1e-8 and ARENA.collidepoint(self.pos)
    def draw(self):
        d=self.vel.normalize();p=self.pos
        if graphics_level==0:
            smooth_draw132.circle(screen,self.color,p,8);return
        CombatVisuals.comet(p,d,self.color,42,12,star=True)
        side=pygame.Vector2(-d.y,d.x)
        for sign in (-1,1):
            q=p-d*17+side*sign*12
            CombatVisuals.star(screen,q,5,(255,244,172))

class StarNovaOrb:
    def __init__(self,owner,angle):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.vel=pygame.Vector2(math.cos(angle),math.sin(angle))*(219.9/2.5)
        self.damage=1600*(owner.damage/960.);self.heal=1600;self.radius=22.5;self.life=2.5;self.pierce=True;self.hit_targets=set();self.heal_targets=set();self.color=(255,150,240)
    def update(self,dt,obstacles,fighters,bears):
        if not self.owner.alive or self.life<=1e-8 or getattr(self.owner,'nova_orb',None) is not self:
            if getattr(self.owner,'nova_orb',None) is self:self.owner.nova_orb=None
            return False
        a=self.pos.copy();b=a+self.vel*dt;self.pos=b;self.life-=dt
        for target in [*fighters,*bears]:
            if not target.alive:continue
            same=target.team==self.team
            if same:
                if target in self.heal_targets:continue
                t=segment_circle_entry(a,b,target.pos.x,target.pos.y,self.radius+target.radius)
                if t is not None:
                    heal_fighter(target,self.heal,source=self.owner);self.heal_targets.add(target);add_effect(target.pos,22,(126,255,220),.24,2)
            else:
                if target in self.hit_targets:continue
                t=segment_circle_entry(a,b,target.pos.x,target.pos.y,self.radius+target.radius)
                if t is not None:
                    if target.hurt(self.damage,self.owner)>0:self.owner.charge_super(8)
                    self.hit_targets.add(target);add_effect(target.pos,24,(255,166,226),.28,3)
        damage_devices_segment(self.owner,a,b,self.radius,self.damage,self.hit_targets,through_wall=True)
        if self.life<=1e-8 or not ARENA.collidepoint(self.pos):
            if getattr(self.owner,'nova_orb',None) is self:self.owner.nova_orb=None
            return False
        return True
    def draw(self):
        p=self.pos;d=self.vel.normalize()
        CombatVisuals.comet(p,d,(255,130,220),35,17,star=True)
        smooth_draw132.circle(screen,(255,181,235),p,round(self.radius)+4,2)
        for i in range(3):
            q=p+pygame.Vector2(1,0).rotate(pygame.time.get_ticks()*.22+i*120)*26
            CombatVisuals.star(screen,q,5,(255,248,220))

@lru_cache(maxsize=1)
def nova_field_glow():
    r=130; img=pygame.Surface((2*r,2*r),pygame.SRCALPHA)
    draw134.circle(img,(214,106,255,28),(r,r),r-1)
    draw134.circle(img,(255,190,245,35),(r,r),r-14,1)
    return img

class StarNovaField(DamageableDevice):
    def __init__(self,owner):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.radius=15.;self.aura_radius=129.9;self.hp=self.max_hp=3000.*summon_scale(owner);self.alive=True
    def update(self,fighters,dt):
        if not self.alive:return
        self.hp-=self.max_hp*.15*dt
        if self.hp<=0:
            self.hp=0.;self.alive=False;add_effect(self.pos,45,(255,188,230),.35,4);return
    def draw(self):
        r=round(self.aura_radius); x,y=self.pos
        # A translucent gravity field, an animated ring and a separate central device.
        screen.blit(nova_field_glow(), (round(x)-r,round(y)-r))
        smooth_draw132.circle(screen,(255,166,232),self.pos,r,2)
        phase=pygame.time.get_ticks()*.003
        draw134.arc(screen,(255,241,255),(x-r,y-r,2*r,2*r),phase,phase+1.5,4)
        smooth_draw132.ellipse(screen,(58,37,77),(x-18,y+4,36,13))
        smooth_draw132.circle(screen,(97,62,137),self.pos,16)
        smooth_draw132.circle(screen,(255,226,246),self.pos,11,3)
        smooth_draw132.circle(screen,(255,190,245),self.pos,6)
        draw_health_bar(self.pos.x,self.pos.y-24,self.hp,self.max_hp)
        draw_text('둥둥',self.pos.x,self.pos.y+26,WHITE,SMALL,True)


class NovaSwordEffect(Effect):
    """Visual-only 135-degree sword sweep, using the shared effect lifecycle."""
    def __init__(self, pos, heading, reach, boosted):
        super().__init__(pos, reach, (199, 112, 255) if boosted else (255, 191, 48), .32, 6)
        self.heading = heading.copy()
        self.pad = math.ceil(reach + 10)
        self.layer = pygame.Surface((self.pad*2+1, self.pad*2+1), pygame.SRCALPHA)
        center = pygame.Vector2(self.pad, self.pad)
        self.rays = [self.heading.rotate(-67.5 + 135*i/24) for i in range(25)]
        self.center = center
    def draw(self):
        progress = clamp(1-self.life/self.max_life, 0., 1.)
        fade = min(1., (1-progress)*2.4)
        layer = self.layer; layer.fill((0,0,0,0))
        c = self.center; r = self.radius
        def path(radius):
            return [c + v*radius for v in self.rays]
        def rgba(color, alpha):
            return (*color, round(alpha*fade))
        outer = path(r)
        # Whole attack sector remains readable even on the very first frame.
        draw134.polygon(layer, rgba(self.color, 65), [c]+outer)
        draw134.polygon(layer, rgba(self.color, 235), outer + [c+v*(r-8-25*math.sin(math.pi*i/24)) for i,v in reversed(list(enumerate(self.rays)))])
        draw134.lines(layer, rgba(self.color, 255), False, outer, 7)
        draw134.lines(layer, rgba((255,250,221), 255), False, path(r-5), 4)
        draw134.lines(layer, rgba((255,239,176), 170), False, path(r*.70), 2)
        # Bright sweeping blade and sparks travel along the arc, without adding damage.
        index = min(24, round(progress*34))
        v = self.rays[index]; tip = c+v*(r-9); start=c+v*20
        draw134.line(layer, rgba(self.color, 225), start, tip, 13)
        draw134.line(layer, rgba((255,255,242), 255), start, tip, 5)
        for j in (max(0,index-5),index,min(24,index+4)):
            q=c+self.rays[j]*(r-12*progress)
            size=max(2,round(5*fade))
            draw134.line(layer, rgba((255,255,220), 240), q-(size,0), q+(size,0), 2)
            draw134.line(layer, rgba((255,255,220), 240), q-(0,size), q+(0,size), 2)
        screen.blit(layer, (round(self.pos.x)-self.pad, round(self.pos.y)-self.pad))

def star_nova_melee(self,target,fighters,bears):
    d=direction(self.pos,target);reach=110.1;half=math.cos(math.radians(67.5))
    damage=2200*(self.damage/960.)*(1+getattr(self,'nova_damage_bonus',0))*hyper_damage(self)
    hit=False
    if len(current_effects)<160:current_effects.append(NovaSwordEffect(self.pos,d,reach,hyper_on(self)))
    for actor in (*fighters,*bears):
        if not actor.alive or actor is self:continue
        off=actor.pos-self.pos;dist2=off.length_squared()
        if dist2>(reach+actor.radius)**2 or dist2<=1e-16:continue
        if d.dot(off)<half*math.sqrt(dist2):continue
        if actor.team==self.team:
            if self.star==1:
                actual=heal_fighter(actor,NOVA_ALLY_HEAL,source=self)
                heal_super_from_amount(self,actual)
            continue
        actual=actor.hurt(damage,self)
        if actual>0:
            self.charge_super(20.625);heal_fighter(self,actual*.30,reason="lifesteal");hit=True
            if self.star==0 and actor in fighters and actor.name in NAMES:
                self.nova_damage_bonus=min(.20,self.nova_damage_bonus+.04)
    for device in enemy_devices(self.team):
        off=device.pos-self.pos;length=off.length()
        if length<=reach+device.radius and (length<=device.radius or d.dot(off)>=half*length):device.hurt(damage,self)
    melee_objectives(self,self.pos,self.pos+d*reach,58,damage,devices=False)
    return hit


def start_nova_dash(self,target,hyper):
    d=direction(self.pos,target)
    self.nova_dash_dir=d;self.nova_dash_left=min(NOVA_DASH_RANGE,distance(self.pos,target));self.nova_dash_speed=NOVA_DASH_SPEED;self.nova_dash_damage=600*(self.damage/960.)*hyper_damage(self);self.nova_dash_hits=set();self.nova_dash_hyper=hyper;self.nova_landed=False

# ===== src/ai/brawler_specialists.py =====
def update_ai(bot,fighters,bears,dt,obstacles,shots):
    if not bot.alive or bot.stun_timer>0 or bot.jump_timer>0 or getattr(bot,'lift_timer',0)>0:return
    if not is_floating(bot):
        ring=next((d for d in enemy_devices(bot.team) if isinstance(d,DamianSpeaker) and bot.pos.distance_squared_to(d.center)<150**2),None)
        if ring is not None:
            enemy=get_target(bot,fighters,bears)
            if enemy is None or enemy.pos.distance_squared_to(ring.center)>150**2:
                near=min((d for d in enemy_devices(bot.team) if isinstance(d,DamianSpeaker) and d.owner is ring.owner),key=lambda d:bot.pos.distance_squared_to(d.pos),default=None)
                if near is not None:
                    if normal_attack_ready(bot) and area_contains(bot.pos,bot.attack_range,near.pos,near.radius) and not wall_blocks(bot.pos,near.pos,obstacles):bot.attack(near.pos,shots,fighters,bears)
                    else:bot_move_toward(bot,near.pos,dt,obstacles)
                    return
    if is_floating(bot):
        enemy=get_target(bot,fighters,bears)
        if enemy is not None:
            d=direction(bot.pos,enemy.pos);bot.move(d.x,d.y,dt,obstacles)
        return
    if bot.name=='스타 노바' and (bot.nova_dash_left>0 or bot.nova_dash_moved):return
    return ai_tactical_combat(bot,fighters,bears,dt,obstacles,shots)

def ai_nova_combat(bot,fighters,bears,dt,obstacles,shots):
    enemy=get_target(bot,fighters,bears)
    if enemy is None:return ai_advanced_specialists(bot,fighters,bears,dt,obstacles,shots)
    d=distance(bot.pos,enemy.pos);clear=not wall_blocks(bot.pos,enemy.pos,obstacles);aim=lead68(bot,enemy)
    if bot.nova_form_timer>0:
        if d>90 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        elif d<55 and bot.hp<bot.max_hp*.35:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*100,dt,obstacles)
        if clear and d<=bot.attack_range+15 and random.random()<dt*(1.5,8,45)[difficulty]:bot.attack(aim,shots,fighters,bears)
    else:
        if bot.gadget_choice==1 and bot.gadget_cd<=0 and bot.nova_orb is None and 100<d<220:bot.use_gadget(aim,bears,fighters)
        elif bot.gadget_choice==1 and bot.nova_orb is not None and d<120 and random.random()<dt*2:bot.use_gadget(aim,bears,fighters)
        if bot.gadget_choice==0 and bot.gadget_cd<=0 and bot.hp<bot.max_hp*.6:bot.use_gadget(bot.pos,bears,fighters)
        if bot.super_charge>=100 and 55<d<180:
            bot.use_super(enemy.pos,shots,fighters,bears)
            if bot.super_charge<100 or bot.dash_timer>0:return
        if d>120 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        elif d<70 and bot.hp<bot.max_hp*.4:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*100,dt,obstacles)
        if clear and d<=bot.attack_range+20 and random.random()<dt*(1.2,7,45)[difficulty]:bot.attack(aim,shots,fighters,bears)


# Brawler-specific combat implementations and construction.

# ===== src/brawlers/shelly.py =====
class Shelly(Fighter):
    """셸리 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '셸리'
    def _core_attack(self, target, projectiles, fighters, bears):
        prepared = self._prepare_attack(target)
        if prepared is None:
            return
        d, angle = prepared
        spread = math.pi / 12 if self.gadget_timer <= 0 else math.radians(5)
        add_effect(self.pos + d * 20, 18, (255, 240, 170), 0.2, 3)
        for offset in [-spread, -spread / 2, 0, spread / 2, spread]:
            projectiles.append(Projectile(self, self.pos, angle + offset, (429.9 if self.gadget_timer > 0 else 309.9) * (1.5 if hyper_on(self) else 1), self.damage * hyper_damage(self), (255, 220, 130), 5, max_range=self.attack_range * (10 / 7.67 if self.gadget_timer > 0 else 1)))
        self.ammo -= 1
        self.attack_cooldown = 0.25
    def _super54(self, target, shots, fighters, bears):
        before = len(shots)
        result = self._super53(target, shots, fighters, bears)
        if self.star == 0 and len(shots) > before:
            group = ImpactFire(self)
            fire_zones.append(group)
            for shot in shots[before:]:
                if isinstance(shot, Projectile):
                    shot.fire_group = group
                    group.pending += 1
        return result
    def _core_use_super(self, target, projectiles, fighters, bears):
        prepared = self._prepare_super(target)
        if prepared is None:
            return
        d, angle = prepared
        add_effect(self.pos, 45, (255, 240, 150), 0.35, 4)
        for offset in [*[(i - 4) * math.pi / 32 for i in range(9)]]:
            projectiles.append(Projectile(self, self.pos, angle + offset * (1.33 if hyper_on(self) else 1), 412.8, 720 * hyper_damage(self), YELLOW, 10, pierce=True, max_range=230.1))
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0 or (self.root_timer > 0 and self.gadget_choice == 0):
            return
        return self._gadget61(target, bears, fighters)
    def _gadget4(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        self.gadgets = 2
        self.gadget_cd = gadget_cooldown(self)
        result = self._core_use_gadget(target, bears, fighters)
        self.gadgets = 2
        return result
    def _core_use_gadget(self, target, bears, fighters=None):
        prepared = self._prepare_gadget(fighters)
        if prepared is None:
            return
        fighters, choice, enemies = prepared
        if choice == 0:
            self.start_dash(target, 99.9)
            self.ammo = 3
            self.reload_timer = 0
            self.invulnerable_timer = max(self.invulnerable_timer, self.dash_timer)
            add_effect(self.pos, 48, (170, 220, 255), 0.3, 3)
        else:
            self.gadget_timer = 5
        self.gadgets -= 1
        if choice == 1:
            add_effect(self.pos, 75, (255, 225, 140), 0.4, 3)

# ===== src/brawlers/el_primo.py =====
class ElPrimo(Fighter):
    """엘 프리모 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '엘 프리모'
    def _core_attack(self, target, projectiles, fighters, bears):
        prepared = self._prepare_attack(target)
        if prepared is None:
            return
        d, angle = prepared
        self.hyper_combo = hyper_on(self)
        self.gear_combo_damage = gear_damage(self)
        self.ammo -= 1
        self.el_combo_hits = 4
        self.el_combo_timer = 0
        self.el_combo_direction = pygame.Vector2(d)
        self.attack_cooldown = 0.65
        self.process_combo(0, fighters, bears)
    def _super63(self, target, shots, fighters, bears):
        if self.lift_timer > 0 or self.root_timer > 0:
            return
        return self._super61(target, shots, fighters, bears)
    def _core_use_super(self, target, projectiles, fighters, bears):
        prepared = self._prepare_super(target)
        if prepared is None:
            return
        d, angle = prepared
        destination = self.pos + d * min(270, distance(self.pos, target))
        destination.x = clamp(destination.x, ARENA.left + self.radius, ARENA.right - self.radius)
        destination.y = clamp(destination.y, ARENA.top + self.radius, ARENA.bottom - self.radius)
        free_destination = find_free_position(destination, movement_radius(self), current_obstacles, None, None, 110)
        if free_destination is None:
            self.super_charge = 100
            return
        self.hyper_jump = hyper_on(self)
        self.gear_jump_damage = gear_damage(self)
        self.jump_start = pygame.Vector2(self.pos)
        self.jump_end = pygame.Vector2(free_destination)
        self.jump_duration = max(0.08, distance(self.jump_start, self.jump_end) / 159.9)
        self.jump_timer = self.jump_duration
        self.jump_height = 0
        self.jump_landing_pending = False
        self.jump_trail_timer = 0
        add_effect(self.pos, 35, (255, 175, 85), 0.35, 4)
        add_effect(free_destination, 65, (255, 190, 75), 0.45, 4)
    _gadget63=Shelly._gadget63
    def _core_use_gadget(self, target, bears, fighters=None):
        prepared = self._prepare_gadget(fighters)
        if prepared is None:
            return
        fighters, choice, enemies = prepared
        if choice == 0:
            enemy = min(enemies, key=lambda f: distance(self.pos, f.pos), default=None)
            if enemy and distance(self.pos, enemy.pos) < 115:
                enemy.hurt(enemy.max_hp * 0.1, self)
                add_effect(enemy.pos, 42, (255, 165, 100), 0.35, 4)
                enemy.pos = find_free_position(enemy.pos + direction(self.pos, enemy.pos) * 90, movement_radius(enemy), current_obstacles, fighters, enemy, 100) or enemy.pos
        else:
            self.shield_timer = 4
            add_popup(self.pos, '보호막 35% 피해 감소', (100, 210, 255))
        self.gadgets -= 1
        if choice == 1:
            add_effect(self.pos, 55, (100, 210, 255), 0.4, 3)

# ===== src/brawlers/nita.py =====
class Nita(Fighter):
    """니타 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '니타'
    def _core_attack(self, target, projectiles, fighters, bears):
        prepared = self._prepare_attack(target)
        if prepared is None:
            return
        d, angle = prepared
        add_effect(self.pos + d * 22, 19, (225, 190, 255), 0.2, 3)
        projectiles.append(Projectile(self, self.pos, angle, 271.8 * (1.25 if hyper_on(self) else 1), self.damage * hyper_damage(self), (205, 155, 255), 31 if hyper_on(self) else 25, pierce=True, max_range=self.attack_range * (1.25 if hyper_on(self) else 1)))
        self.ammo -= 1
        self.attack_cooldown = 0.25
    def _super53(self, target, shots, fighters, bears):
        before = self.super_charge
        previous = self.reveal
        old_bear = next((b for b in bears if b.owner is self and b.alive and not is_shadow(b)), None)
        result = self._super_poco(target, shots, fighters, bears)
        if before >= 100 and self.super_charge < 100:
            if self.star == 1 and any((b.owner is self and b.alive and (b is not old_bear) for b in bears)):
                self.nita_reload = 3.0
            hide_bo_attack(self, previous)
        return result
    def _core_use_super(self, target, projectiles, fighters, bears):
        prepared = self._prepare_super(target)
        if prepared is None:
            return
        d, angle = prepared
        spawn = find_free_position(self.pos + d * min(150, distance(self.pos, target)), ACTOR_MOVE_RADIUS, current_obstacles, fighters + bears, None, 180)
        if spawn is not None:
            add_effect(spawn, 65, (190, 125, 255), 0.55, 5)
            bears[:] = [b for b in bears if b.owner is not self]
            bear=Bear(spawn,self.team,self);bear.hp*=summon_scale(self);bear.max_hp*=summon_scale(self);bear.damage*=summon_scale(self);bears.append(bear)
    def _core_use_gadget(self, target, bears, fighters=None):
        prepared = self._prepare_gadget(fighters)
        if prepared is None:
            return
        fighters, choice, enemies = prepared
        friendly_bears = [b for b in bears if b.alive and b.team == self.team and not is_shadow(b)]
        if choice == 0:
            for bear in friendly_bears:
                add_effect(bear.pos, 115, (190, 130, 255), 0.55, 3)
                for enemy in enemies:
                    if distance(bear.pos, enemy.pos) < 115:
                        enemy.stun_timer = max(enemy.stun_timer, 1.2)
        else:
            for bear in friendly_bears:
                actual = min(1000, bear.max_hp - bear.hp)
                bear.hp += actual
                if actual > 0:
                    add_popup(bear.pos, f'+{int(actual)} HP', (100, 255, 130))
                bear.buff_timer = 5
            if not friendly_bears:
                heal_fighter(self, 900)
        self.gadgets -= 1
        if choice == 1:
            add_effect(self.pos, 65, (180, 130, 255), 0.4, 3)

# ===== src/brawlers/mortis.py =====
class Mortis(Fighter):
    """모티스 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '모티스'
    def _attack63(self, target, shots, fighters, bears):
        if self.lift_timer > 0 or self.root_timer > 0:
            return
        return self._attack61(target, shots, fighters, bears)
    def _attack54(self, target, shots, fighters, bears):
        before = self.ammo
        result = self._attack53(target, shots, fighters, bears)
        if self.ammo < before:
            self.hyper_dash = hyper_on(self)
            if self.hyper_dash:
                self.ghost_path = GhostAttack(self)
                ghosts.append(self.ghost_path)
        return result
    def _attack4(self, target, projectiles, fighters, bears):
        if not normal_attack_ready(self):
            return
        self.reveal = 1.5
        if self.mortis_left > 0:
            return
        self.long_dash = self.attack_range > 100
        self.gear_dash_damage = gear_damage(self)
        self.mortis_dir = direction(self.pos, target)
        self.mortis_left = self.attack_range
        self.mortis_speed = 270 * self.attack_range / 80.1
        self.mortis_bat = False
        self.mortis_hits.clear()
        self.mortis_idle = 0
        self.attack_range = 80.1
        self.ammo -= 1
        self.attack_cooldown = 0.3
        self.heal_delay = 3
        return
    def _super4(self, target, projectiles, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        if self.mortis_bat and self.mortis_left > 0:
            return
        self.reveal = 1.5
        return self._core_use_super(target, projectiles, fighters, bears)
    def _core_use_super(self, target, projectiles, fighters, bears):
        prepared = self._prepare_super(target)
        if prepared is None:
            return
        d, angle = prepared
        shot = Projectile(self, self.pos, angle, 271.8, 1800 * hyper_damage(self), (180, 190, 255), 40, pierce=True, max_range=300)
        shot.return_enabled = hyper_on(self)
        projectiles.append(shot)
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0 or (self.root_timer > 0 and self.gadget_choice == 1):
            return
        return self._gadget61(target, bears, fighters)
    def _gadget4(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0):
            return
        if self.mortis_left > 0:
            return
        self.gadget_cd = gadget_cooldown(self)
        if self.gadget_choice == 0:
            add_effect(self.pos, 80.1, (190, 170, 255), 0.4, 4)
            for enemy in (fighters or []) + bears:
                if enemy.alive and enemy.team != self.team and (distance(self.pos, enemy.pos) <= 80.1 + enemy.radius) and (not wall_blocks(self.pos, enemy.pos, current_obstacles)):
                    enemy.hurt(2600 if enemy.hp <= enemy.max_hp * 0.5 else 2000, self)
        else:
            self.mortis_dir = direction(self.pos, target)
            self.mortis_left = 99.9
            self.mortis_speed = 99.9
            self.mortis_bat = True
            self.mortis_hits.clear()
            self.invulnerable_timer = max(self.invulnerable_timer, 1.0)
            self.mortis_origin = self.pos.copy()
        return

# ===== src/brawlers/bo.py =====
class Bo(Fighter):
    """보 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '보'
    def _core_attack(self, target, projectiles, fighters, bears):
        prepared = self._prepare_attack(target)
        if prepared is None:
            return
        d, angle = prepared
        spread = math.radians(7.5)
        add_effect(self.pos + d * 22, 17, (255, 195, 65), 0.25, 4)
        count = 4 if hyper_on(self) else 3
        dmg = self.damage * hyper_damage(self)
        shots = [(angle - spread + 2 * spread * i / (count - 1), 30 * (1 + 0.67 * i / (count - 1)) if count == 4 else 30) for i in range(count)]
        projectiles.append(bo_arrow(self, shots[0][0], dmg, shots[0][1]))
        self.bo_shots.extend([[0.2 * i, a, dmg, rad] for i, (a, rad) in enumerate(shots[1:], 1)])
        self.ammo -= 1
        self.attack_cooldown = 0.2 * (count - 1)
    def _balance_super(self, target, shots, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.stun_timer > 0:
            return
        if not hyper_on(self):
            current_mines[:] = [m for m in current_mines if m.owner is not self]
        count = 5 if hyper_on(self) else 3
        d = direction(self.pos, target)
        center = self.pos + d * min(260.1, distance(self.pos, target))
        self.super_charge = 0
        for i in range(count):
            pos = center + pygame.Vector2(30, 0).rotate(i * 360 / count)
            pos.x = clamp(pos.x, ARENA.left + 12, ARENA.right - 12)
            pos.y = clamp(pos.y, ARENA.top + 12, ARENA.bottom - 12)
            mine = Mine(pos, self.team, self)
            mine.damage *= hyper_damage(self)
            mine.destination = pos.copy()
            mine.origin = self.pos.copy()
            mine.pos = self.pos.copy()
            mine.flight_total = max(0.01, distance(mine.origin, pos) / (239.1 * (1.5 if self.star == 1 else 1)))
            mine.flight = mine.flight_total
            current_mines.append(mine)
        return
    def _core_use_gadget(self, target, bears, fighters=None):
        prepared = self._prepare_gadget(fighters)
        if prepared is None:
            return
        fighters, choice, enemies = prepared
        if choice == 0:
            current_totems.append(Totem(self.pos, self.team, self))
            add_effect(self.pos, 110, (120, 230, 170), 0.55, 3)
        else:
            for mine in current_mines[:]:
                if mine.owner is self:
                    add_effect(mine.pos, mine.explosion_radius, (255, 145, 145), 0.5, 5)
                    for enemy in enemies:
                        if distance(mine.pos, enemy.pos) <= mine.explosion_radius:
                            enemy.hurt(mine.damage, self)
                    # Bo's gadget detonates his mines immediately; include enemy safes.
                    for objective in active_objectives:
                        if objective_area_contains(mine.pos, mine.explosion_radius, objective):
                            area_objective(self, objective, mine.damage)
                    damage_devices_area(self,mine.pos,mine.explosion_radius,mine.damage)
                    mine.alive = False
                    current_mines.remove(mine)
        self.gadgets -= 1

# ===== src/brawlers/poco.py =====
class Poco(Fighter):
    """포코 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '포코'
    def _attack_poco(self, target, shots, fighters, bears):
        clear_poco_status(self)
        if not normal_attack_ready(self):
            return
        self.ammo -= 1
        self.attack_cooldown = 0.25
        self.heal_delay = 3.0
        self.reveal = 1.5
        shots.append(PocoWave(self, target))
        animate(self, target)
    def _super_poco(self, target, shots, fighters, bears):
        clear_poco_status(self)
        if not self.alive or self.stun_timer > 0 or self.jump_timer > 0 or (self.silence_timer > 0) or (self.super_charge < 100):
            return
        self.super_charge = 0
        self.reveal = 1.5
        hyper_heal(self, self, 4200, hyper_on(self))
        shots.append(PocoWave(self, target, True))
        animate(self, target, True)
    def _gadget_poco(self, target, bears, fighters=None):
        clear_poco_status(self)
        if not self.alive or self.gadget_cd > 0 or self.stun_timer > 0 or (self.jump_timer > 0) or (self.silence_timer > 0):
            return
        self.gadget_cd = gadget_cooldown(self)
        if self.gadget_choice == 0:
            self.poco_field = 3.0
            self.poco_pulses = 3
            self.poco_tick = 1.0
        else:
            self.poco_protect = 6.0
            for f in fighters or active_fighters:
                clear_poco_status(f)

# ===== src/brawlers/barley.py =====
class Barley(Fighter):
    """발리 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '발리'
    def _attack61(self, target, shots, fighters, bears):
        if not normal_attack_ready(self) or self.jump_landing_pending:
            return
        self.ammo -= 1
        self.attack_cooldown = 0.25
        self.heal_delay = 3.0
        self.reveal = 1.5
        damage = self.damage * (1.125 if self.star == 1 else 1.0) * hyper_damage(self)
        shots.append(BottleField(self, barley_pattern(self, target), 'normal', damage, 17.5))
        if self.star == 0:
            heal_fighter(self, 540)
        animate(self, target)
    def _super61(self, target, shots, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.jump_timer > 0 or self.jump_landing_pending or (self.stun_timer > 0) or (self.silence_timer > 0):
            return
        boost = hyper_on(self)
        shots.append(BottleField(self, barley_pattern(self, target, True, boost), 'hyper' if boost else 'super', 1600 * hyper_damage(self), 12.58, 90 if boost else 60, 150.3, 4, 3.9))
        self.super_charge = 0.0
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target, True)
    def _gadget61(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.jump_timer > 0 or self.jump_landing_pending or (self.stun_timer > 0) or (self.silence_timer > 0):
            return
        fs = active_fighters if fighters is None else fighters
        if self.gadget_choice == 0:
            field = BottleField(self, [self.pos], 'syrup', radius=75, ticks=0, duration=4.0, delay=0.0)
            current_new_shots.append(field)
            syrup_cache.append(field)
        else:
            centers = [a.pos.copy() for a in fs if a.alive and a.team == self.team and (distance(self.pos, a.pos) <= 180)]
            if not centers:
                centers = [self.pos.copy()]
            current_new_shots.append(BottleField(self, centers, 'heal', radius=60, ticks=5, duration=5.0, delay=1.0))
        self.gadget_cd = gadget_cooldown(self)
        add_effect(self.pos, 26, (105, 244, 135), 0.3, 3)

# ===== src/brawlers/piper.py =====
class Piper(Fighter):
    """파이퍼 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '파이퍼'
    def _attack61(self, target, shots, fighters, bears):
        if not normal_attack_ready(self) or self.jump_landing_pending:
            return
        self.ammo -= 1
        self.attack_cooldown = 0.25
        self.heal_delay = 3.0
        self.reveal = 1.5
        shots.append(PiperBullet(self, target, getattr(self, 'piper_homing', False)))
        self.piper_homing = False
        animate(self, target)
    _super63=ElPrimo._super63
    def _super61(self, target, shots, fighters, bears):
        if not self.alive or self.super_charge < 100 or self.jump_timer > 0 or self.jump_landing_pending or (self.stun_timer > 0) or (self.silence_timer > 0):
            return
        boost = hyper_on(self)
        end = aimed_point(self, target, 260.1)
        end = bounded_point(end, self.radius + 2)
        if not boost:
            end = find_free_position(end, movement_radius(self), current_obstacles, None, None, 110)
            if end is None or distance(self.pos, end) > 260.1 + 1e-06:
                return
        self.jump_start = self.pos.copy()
        self.jump_end = end.copy()
        self.jump_duration = 1.2 if boost else 3.0
        self.jump_timer = self.jump_duration
        self.jump_height = 0.0
        self.jump_landing_pending = False
        self.jump_trail_timer = 0.0
        self.piper_jump_boost = boost
        self.knockback_timer = 0.0
        n = 6 if boost else 4
        for i in range(n):
            shots.append(PiperGrenade(self, self.pos + pygame.Vector2(35, 0).rotate(i * 360 / n), 0.65 + i * 0.15, boost))
        self.super_charge = 0.0
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target, True)
    def _gadget61(self, target, bears, fighters=None):
        if not self.alive or self.gadget_cd > 0 or self.jump_timer > 0 or self.jump_landing_pending or (self.stun_timer > 0) or (self.silence_timer > 0):
            return
        fs = active_fighters if fighters is None else fighters
        if self.gadget_choice == 0:
            enemies = [a for a in fs + bears if a.alive and a.team != self.team and visible_to(self, a) and (distance(self.pos, a.pos) <= 180) and (not wall_blocks(self.pos, a.pos, current_obstacles))]
            if not enemies:
                return
            current_new_shots.append(PiperBullet(self, min(enemies, key=lambda e: distance(self.pos, e.pos)).pos, gadget=True))
        else:
            if getattr(self, 'piper_homing', False):
                return
            self.piper_homing = True
        self.gadget_cd = gadget_cooldown(self)
        add_effect(self.pos, 26, (105, 244, 135), 0.3, 3)

# ===== src/brawlers/mina.py =====
class Mina(Fighter):
    """미나 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '미나'
    def _attack63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        if not normal_attack_ready(self) or self.jump_landing_pending or blocked63(self):
            return
        self.ammo -= 1
        self.heal_delay = 3.0
        self.reveal = 1.5
        heading = direction(self.pos, target)
        boost = hyper_on(self)
        animate(self, target)
        stage = self.mina_stage
        self.mina_stage = (stage + 1) % 3
        self.mina_combo = 1.35 if stage < 2 else 0.0
        self.attack_range = MINA_RANGES[self.mina_stage]
        self.attack_cooldown = 0.5 if stage == 2 else 0.25
        damage = MINA_DAMAGE[stage] * (self.damage / 1600.0) * hyper_damage(self)
        heal = 0.5 if stage == 2 and self.star == 0 else 0.0
        if stage == 2:
            start_mina_dash(self)
            self.mina_pending = [0.5, heading, stage, damage, heal, boost]
        else:
            spawn_mina_attack(self, heading, stage, damage, heal, boost, shots)
            start_mina_dash(self)
    def _super63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        if blocked63(self) or self.super_charge < 100:
            return
        boost = hyper_on(self)
        if self.mina_pending is not None:
            return
        heading = direction(self.pos, target)
        shots.append(NewCombatShot(self, heading, 'mina_super', 2000 * hyper_damage(self), 25.0, 210.0, 300.0 if boost else 219.9, 40.05, (-28.35, 0, 28.35) if boost else (0,), True, boost, self.mina_ready, root=self.star == 1))
        self.mina_ready = False
        if self.mina_stage:
            self.mina_combo = 1.35
        start_mina_dash(self)
        self.super_charge = 0.0
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target, True)
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0:
            return
        if blocked63(self) or self.gadget_cd > 0:
            return
        if self.gadget_choice == 0:
            self.windmill = 1.0
            self.windmill_pos = self.pos.copy()
        else:
            if self.mina_ready:
                return
            self.mina_ready = True
        self.gadget_cd = gadget_cooldown(self)
        add_effect(self.pos, 28, (119, 246, 154), 0.3, 3)

# ===== src/brawlers/edgar.py =====
class Edgar(Fighter):
    """에드거 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '에드거'
    def _attack63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        if not normal_attack_ready(self) or self.jump_landing_pending or blocked63(self):
            return
        self.ammo -= 1
        self.heal_delay = 3.0
        self.reveal = 1.5
        heading = direction(self.pos, target)
        boost = hyper_on(self)
        animate(self, target)
        self.attack_cooldown = 0.4 if boost else 0.2
        punch63(self, heading, boost, shots)
    def _super63(self, target, shots, fighters, bears):
        if self.lift_timer > 0 or self.root_timer > 0:
            return
        if blocked63(self) or self.super_charge < 100:
            return
        boost = hyper_on(self)
        if not start_edgar_jump(self, target, 'super'):
            return
        if boost:
            self.edgar_rage_flag = True
        self.super_charge = 0.0
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target, True)
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0 or (self.root_timer > 0 and self.gadget_choice == 0):
            return
        if blocked63(self) or self.gadget_cd > 0:
            return
        if self.gadget_choice == 0:
            if self.edgar_grapple:
                return
            self.edgar_grapple = True
            current_new_shots.append(EdgarGrapple(self, direction(self.pos, target)))
        else:
            self.extra_shield = 3700.0;self._shield_source126=None
            self.extra_shield_time = 7.0
            self.extra_shield_rate = 3700 / 7
            self.edgar_cc = 1.0
            clear_poco_status(self)
        self.gadget_cd = gadget_cooldown(self)
        add_effect(self.pos, 28, (119, 246, 154), 0.3, 3)

# ===== src/brawlers/meg.py =====
class Meg(Fighter):
    """메그 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '메그'
    def _attack63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        return meg_attack(self, target, shots)
    def _super63(self, target, shots, fighters, bears):
        if self.lift_timer > 0:
            return
        return meg_super(self, target, fighters, bears)
    def _gadget63(self, target, bears, fighters=None):
        if self.lift_timer > 0:
            return
        return meg_gadget(self, target)

# ===== src/brawlers/star_nova.py =====
class StarNova(Fighter):
    """스타 노바 combat behavior. Shared engine and status effects are inherited."""
    BRAWLER_NAME = '스타 노바'
    def _attack74(self, target, shots, fighters, bears):
        if is_floating(self):
            return
        if not normal_attack_ready(self) or blocked63(self) or self.nova_dash_left > 0 or (self.nova_pending is not None):
            return
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target)
        angle = math.atan2((target - self.pos).y, (target - self.pos).x)
        if self.nova_form_timer > 0:
            if not hyper_on(self):
                self.ammo -= 1
            self.attack_cooldown = NOVA_SWORD_INTERVAL
            star_nova_melee(self, target, fighters, bears)
        else:
            self.ammo -= 1
            self.attack_cooldown = NOVA_SHOT_INTERVAL
            damage = self.damage * hyper_damage(self)
            heal = NOVA_ALLY_HEAL if self.star == 1 else 0
            shots.append(NovaBolt(self, angle, damage, heal, side=NOVA_BOLT_OFFSETS[0]))
            self.nova_pending = (NOVA_SHOT_INTERVAL, angle, damage, heal)
            add_effect(self.pos + direction(self.pos, target) * 18, 18, (255, 228, 121), 0.15, 2)
    def _super74(self, target, shots, fighters, bears):
        if is_floating(self):
            return
        if blocked63(self) or self.root_timer > 0 or self.super_charge < 100 or (self.nova_dash_left > 0):
            return
        self.super_charge = 0.0
        self.heal_delay = 3.0
        self.reveal = 1.5
        animate(self, target, True)
        start_nova_dash(self, target, hyper_on(self))
        self.nova_form_timer = max(self.nova_form_timer, 7.0)
        self.nova_damage_bonus = 0.0
        add_effect(self.pos, 32, (255, 180, 240), 0.28, 4)
    def _gadget74(self, target, bears, fighters=None):
        if is_floating(self):
            return
        if blocked63(self) or self.nova_dash_left > 0:
            return
        if self.gadget_choice == 1 and self.nova_orb is not None and (self.nova_orb.life > 0):
            q = recover_actor_position(self.nova_orb.pos, movement_radius(self), current_obstacles)
            if valid_position(q, movement_radius(self), current_obstacles):
                self.pos = q.copy()
                self.nova_orb.life = 0.0
                self.nova_orb = None
                add_effect(self.pos, 36, (255, 178, 232), 0.32, 4)
            return
        if self.gadget_cd > 0:
            return
        if self.gadget_choice == 0:
            field = StarNovaField(self)
            current_totems.append(field)
            self.nova_device = field
            tick_float_statuses(fighters if fighters is not None else active_fighters, 0.0, current_obstacles)
            add_effect(self.pos, 50, (255, 186, 239), 0.3, 4)
        else:
            orb = StarNovaOrb(self, math.atan2((target - self.pos).y, (target - self.pos).x))
            self.nova_orb = orb
            current_new_shots.append(orb)
            add_effect(self.pos, 24, (255, 176, 228), 0.2, 3)
        self.gadget_cd = gadget_cooldown(self)
    def _update74(self, dt, shots=None):
        self.nova_dash_moved = False
        self.nova_form_timer = max(0.0, self.nova_form_timer - dt)
        if self.nova_form_timer <= 1e-08:
            self.nova_damage_bonus = 0.0
        if self.nova_dash_left > 0 and self.alive:
            self.nova_dash_moved = True
            step = min(self.nova_dash_left, self.nova_dash_speed * dt)
            before = self.pos.copy()
            self.pos = move_circle(self.pos, self.nova_dash_dir * step, movement_radius(self), current_obstacles)
            self.nova_dash_left = max(0.0, self.nova_dash_left - step)
            if (self.pos - before).dot(self.nova_dash_dir) < step * 0.1:
                self.nova_dash_left = 0.0
            for enemy in [*active_fighters, *active_bears]:
                if enemy.alive and enemy.team != self.team and (enemy not in self.nova_dash_hits) and (distance(self.pos, enemy.pos) <= self.radius + enemy.radius + 12):
                    self.nova_dash_hits.add(enemy)
                    enemy.hurt(self.nova_dash_damage, self)
            melee_objectives(self, before, self.pos, 30, self.nova_dash_damage, self.nova_dash_hits)
            if self.nova_dash_left <= 1e-08 and (not self.nova_landed):
                self.nova_landed = True
                add_effect(self.pos, 34, (255, 200, 235), 0.25, 4)
        self._update67(dt, shots)
        if self.nova_pending is not None:
            if blocked63(self) or is_floating(self):
                self.nova_pending = None
            elif shots is not None:
                delay, angle, damage, heal = self.nova_pending
                delay -= dt
                if delay <= 1e-09:
                    shots.append(NovaBolt(self, angle, damage, heal, side=NOVA_BOLT_OFFSETS[1]))
                    self.nova_pending = None
                else:
                    self.nova_pending = (delay, angle, damage, heal)
        self.speed = 855 / 6 * 0.6 * (1.25 if self.nova_form_timer > 0 else 1.0)
        self.attack_range = 110.1 if self.nova_form_timer > 0 else 170.1
    def _draw74(self):
        if not self.alive:
            return self._draw67()
        p, facing, step = self._draw_pose()
        sprite_fn = hyper_character_sprite if hyper_on(self) else character_sprite
        sprite = sprite_fn(nova_sprite_name(self), facing, step, getattr(self, 'flash_until', 0) > pygame.time.get_ticks(), False)
        blit_fighter_sprite(self,sprite,p,43)
        ui_text(int(self.hp), p[0], p[1] - 62, WHITE, SMALL, True)
        draw_ammo_ui(p[0] - 24, p[1] - 44, self, 14, 5, 2)
        if self.super_charge >= 100:
            smooth_draw132.circle(screen, YELLOW, p, self.radius + 7, 3)
        if self.human:
            smooth_draw132.circle(screen, YELLOW, p, self.radius, 2)
        if self.shield_timer > 0:
            smooth_draw132.circle(screen, (100, 220, 255), p, self.radius + 7, 2)
        if self.invulnerable_timer > 0 or self.jump_timer > 0 or self.jump_landing_pending or (self.nova_dash_hyper and self.nova_dash_left > 0):
            smooth_draw132.circle(screen, (255, 255, 255), p, self.radius + 9, 3)
        if self.nova_form_timer > 0:
            smooth_draw132.ellipse(screen, (255, 186, 238), (p[0] - 24, p[1] - 37, 48, 54), 2)
        draw_health_bar(self.pos.x, self.pos.y - self.jump_height - 51, self.hp, self.max_hp,color=actor_health_color(self),trail=health_trail120(self))
        draw_text('스타 노바 · 변신' if self.nova_form_timer > 0 else '스타 노바', self.pos.x, self.pos.y - self.jump_height + 28, WHITE, SMALL, True)
    def _hurt74(self, damage, attacker=None):
        if is_floating(self):
            return 0
        if self.nova_dash_hyper and self.nova_dash_left > 0:
            return 0
        actual = self._hurt68(damage, attacker)
        if not self.alive:
            self.nova_orb = None
            self.nova_form_timer = 0.0
            self.nova_dash_left = 0.0
            self.float_status = FloatStatus()
            self.nova_pending = None
        return actual
    def _move74(self, dx, dy, dt, obstacles):
        if is_floating(self):
            return super()._move74(dx, dy, dt, obstacles)
        if self.nova_dash_left > 0 or self.nova_dash_moved:
            return
        return self._move63(dx, dy, dt, obstacles)

# --- Sirius / shadow summons -------------------------------------------------

# ===== src/components/shadows.py =====
def is_shadow(f):
    return getattr(f,'shadow_owner',None) is not None

def shadow_scale(f):
    return getattr(f,'shadow_damage_scale',1.)

def sirius_ready(f):
    return f.name!='시리우스' or (not is_shadow(f) and bool(f.shadow_inventory.stock or f.shadow_controller.living()))

def shadow_spec(target):
    if is_shadow(target) or getattr(target,"pve_robot",False) or not isinstance(target,Fighter):return None
    if isinstance(target,TrainingRobot):return ('시리우스',False)
    if target.name not in BRAWLERS:return None
    return (target.name,target.name=='메그' and not target.meg_mech)

class ShadowInventory:
    def __init__(self):self.stock=[];self.hits=0
    def collect(self,target,count=1):
        self.collect_spec(shadow_spec(target),count)
    def collect_spec(self,spec,count=1):
        if spec is None:return
        self.hits+=count
        while self.hits>=4:
            self.hits-=4
            if len(self.stock)<3:self.stock.append(spec)
            else:
                # At full stock, a completed bar resets without replacing a slot.
                self.hits=0;break
    def clear(self):self.stock.clear();self.hits=0

class ShadowController:
    def __init__(self,owner):self.owner=owner;self.units=[];self.destination=None
    def living(self):return [s for s in self.units if s.alive]
    def clear(self):
        for s in self.units:s.alive=False;s.hp=0
        self.units.clear();self.destination=None
    def spawn(self,stock,fighters,bears,heading,anchor=None,anchor_radius=None):
        self.units[:]=self.living()
        origin=self.owner.pos if anchor is None else pygame.Vector2(anchor)
        base_radius=self.owner.radius if anchor_radius is None else anchor_radius
        spawned=[]
        for name,pilot in stock[:]:
            # First find a legal nearby position, then retire the oldest summon.
            r=15 if pilot else 23 if name=='메그' else 17
            desired=origin+heading*(base_radius+r+7)
            # Search locally around the chosen anchor, never teleport across the map.
            q=find_free_position(desired,min(r,ACTOR_MOVE_RADIUS),current_obstacles,fighters+bears,None,120)
            if q is None or q.distance_to(origin)>150:continue
            if len(self.units)>=6:
                old=self.units.pop(0);old.alive=False;old.hp=0
            s=create_fighter(q.x,q.y,self.owner.team,name)
            s.shadow_owner=self.owner;s.owner=self.owner;s.shadow_controller_ref=self
            s.shadow_hp_scale=(.75 if hyper_on(self.owner) else .60)*summon_scale(self.owner)
            s.shadow_damage_scale=(.70 if hyper_on(self.owner) else .55)*summon_scale(self.owner)
            s.shadow_hyper=hyper_on(self.owner)
            s.star=-1;s.gadget_choice=0;set_gears(s,());s.super_charge=0.;s.hyper_charge=0.;s.gadget_cd=999.
            s.bounty=0;s.respawn_protection=0.;s.invulnerable_timer=0.
            if name=='메그':
                if pilot:meg_form(s,False)
                else:s.max_hp=7400*s.shadow_hp_scale;s.hp=s.max_hp;s.meg_saved_hp=4800*s.shadow_hp_scale
            else:s.max_hp=BRAWLERS[name]['hp']*s.shadow_hp_scale;s.hp=s.max_hp
            if name=='메그' and pilot:s.hp=s.max_hp
            if name!='메그' and self.owner.star==0:s.speed*=1.15
            self.units.append(s);bears.append(s);stock.remove((name,pilot));spawned.append(s)
            add_effect(q,48 if s.shadow_hyper else 38,(190,95,255) if s.shadow_hyper else (85,65,105),.35,4)
        return spawned
    def spawn_at_target(self,target,fighters,bears):
        spec=shadow_spec(target)
        if spec is None or not self.owner.alive or is_shadow(self.owner):return []
        heading=pygame.Vector2(getattr(target,'facing5',(1,0)))
        if heading.length_squared()<1e-9:heading=direction(target.pos,self.owner.pos)
        else:heading=heading.normalize()
        return self.spawn([spec],fighters,bears,heading,target.pos,target.radius)
    def command(self,target,follow=False):
        self.destination=None if follow else bounded_point(aimed_point(self.owner,target,300),20)
        for s in self.living():s.ai_path.clear();s.ai_path_timer=0.
    def recall(self,fighters,bears):
        self.command(self.owner.pos,True)
        for i,s in enumerate(self.living()):
            old=s.pos.copy();q=find_free_position(self.owner.pos+pygame.Vector2(46,0).rotate(i*60),movement_radius(s),current_obstacles,fighters+bears,s,130)
            if q is not None and q.distance_to(self.owner.pos)<=165:
                s.pos=q;s._prev68=q.copy();s.knockback_timer=0.;s.dash_timer=0.;s.dash_damage=0.
                if s.name=='모티스':s.mortis_left=0.
                if s.name=='미나':s.mina_dash_left=0.
                add_effect(old,30,PURPLE,.25,3);add_effect(q,30,PURPLE,.3,3)
            heal_fighter(s,s.max_hp*.25,reason="shadow_recall")
    def tick_unit(self,s,dt,fighters,bears,shots,obstacles):
        if not self.owner.alive:s.alive=False;s.hp=0;return
        if not s.alive:return
        s.update(dt,shots)
        if not s.alive or fear_step(s,dt,obstacles):return
        s.process_combo(dt,fighters,bears)
        if s.knockback_timer>0:apply_knockback(s,dt,obstacles);return
        if blocked63(s):return
        safe=storm_escape73(s,obstacles)
        if safe is not None:bot_move_toward(s,safe,dt,obstacles)
        else:
            center=self.owner.pos if self.destination is None else self.destination
            i=self.units.index(s);goal=bounded_point(center+pygame.Vector2(43 if self.destination is None else 32,0).rotate(i*60),s.radius+1)
            if s.pos.distance_to(goal)>24:bot_move_toward(s,goal,dt,obstacles)
        e=get_target(s,fighters,bears)
        if s.name=='더그' and normal_attack_ready(s) and any(a.alive and not is_shadow(a) and a is not s and a.team==s.team and a.hp<a.max_hp and area_contains(s.pos,DOUG_RANGE,a.pos,a.radius) for a in fighters+bears):
            s.attack(s.pos,shots,fighters,bears);return
        if e is not None and normal_attack_ready(s) and s.pos.distance_to(e.pos)<=s.attack_range+e.radius:
            if s.name in ('발리','시리우스','더그') or not wall_blocks(s.pos,e.pos,obstacles):s.attack(lead68(s,e),shots,fighters,bears)

# ===== src/brawlers/sirius.py =====
class SiriusShot:
    def __init__(self,owner,target,kind,damage=0):
        self.owner=owner;self.team=owner.team;self.kind=kind;self.damage=damage;self.pos=owner.pos.copy();self.start=self.pos.copy();self.radius=SIRIUS_RADIUS
        speed=SIRIUS_GADGET_SPEED if kind=='gadget' else SIRIUS_SPEED
        self.heading=direction(owner.pos,target);self.vel=self.heading*speed;self.pierce=False
        self.end=aimed_point(owner,target,SIRIUS_RANGE) if kind=='bomb' else self.start+self.heading*(260.1 if kind=='gadget' else SIRIUS_RANGE)
        self.end=bounded_point(self.end) if kind=='bomb' else self.end
        self.duration=self.start.distance_to(self.end)/speed;self.life=self.duration;self.color=(255,209,72) if kind=='bomb' else (172,100,250)
    def hit(self,target,fighters=None,bears=None):
        if self.kind=='gadget':
            if shadow_spec(target) is not None and not getattr(target,'invulnerable_timer',0) and not is_floating(target) and not getattr(target,'jump_timer',0) and not getattr(target,'lift_timer',0):
                if not poco_immune(target):target.slow_timer=max(target.slow_timer,2.);target.slow_factor=min(target.slow_factor,.8) if target.slow_timer>2 else .8
                if self.owner.alive and not is_shadow(self.owner):
                    self.owner.shadow_controller.spawn_at_target(target,active_fighters if fighters is None else fighters,active_bears if bears is None else bears)
            return
        # Snapshot the form before damage, including a lethal hit to a mech.
        spec=shadow_spec(target)
        if target.hurt(self.damage,self.owner)>0:
            self.owner.charge_from_hit(25.05)
            if self.owner.alive and not is_shadow(self.owner) and spec and not is_shadow(target):
                self.owner.shadow_inventory.collect_spec(spec,2 if self.kind=='moon' and self.owner.star==1 else 1)
    def update(self,dt,obstacles,fighters,bears):
        if is_shadow(self.owner) and not self.owner.shadow_owner.alive:return False
        step=min(dt,max(0.,self.life));self.life-=step
        a=self.pos.copy();b=self.start.lerp(self.end,clamp(1-self.life/max(1e-9,self.duration),0,1)) if self.duration>0 else self.end.copy()
        if self.kind=='bomb':
            self.pos=b
            if self.life>1e-8:return True
            for e in fighters+bears:
                if e.alive and e.team!=self.team and area_contains(b,SIRIUS_BOMB_RADIUS,e.pos,e.radius):self.hit(e)
            damage_devices_area(self.owner,b,SIRIUS_BOMB_RADIUS,self.damage)
            for o in active_objectives:
                if objective_area_contains(b,SIRIUS_BOMB_RADIUS,o):area_objective(self.owner,o,self.damage)
            add_effect(b,SIRIUS_BOMB_RADIUS,(255,206,73),.34,5);return False
        wall,_=first_wall_hit(a,b,self.radius,obstacles)
        barrier=windmill_entry(self.team,a,b,self.radius,active_windmills(fighters)) if self.kind=='moon' else None
        limit=min(1.000001,wall if wall is not None else 2,barrier if barrier is not None else 2)
        hits=[]
        for e in fighters+bears:
            if not e.alive or e.team==self.team or (self.kind=='gadget' and shadow_spec(e) is None):continue
            t=segment_circle_entry(a,b,e.pos.x,e.pos.y,self.radius+e.radius)
            if t is not None and t<limit:hits.append((t,e))
        if self.kind=='moon':
            for device in enemy_devices(self.team):
                t=device_entry127(a,b,device,self.radius)
                if t is not None and t<limit:hits.append((t,device))
            for o in active_objectives:
                if o['hp']<=0 or o['team']==self.team:continue
                t=objective_entry(a,b,o,self.radius)
                if t is not None and t<limit:hits.append((t,o))
        if hits:
            t,e=min(hits,key=lambda pair:pair[0]);self.pos=a.lerp(b,t)
            if isinstance(e,dict):area_objective(self.owner,e,self.damage)
            elif isinstance(e,DamageableDevice):e.hurt(self.damage,self.owner)
            elif getattr(e,'deflect',0)>0:e.charge_super(5)
            else:self.hit(e,fighters,bears)
            add_effect(self.pos,17,self.color,.18,3);return False
        self.pos=a.lerp(b,clamp(limit,0,1))
        return self.life>1e-8 and limit>1 and ARENA.collidepoint(self.pos)
    def draw(self):
        if self.kind=='bomb':
            t=clamp(1-self.life/max(.001,self.duration),0,1);p=self.pos-pygame.Vector2(0,math.sin(t*math.pi)*min(70,self.duration*75))
            smooth_draw132.ellipse(screen,(85,68,67),(self.pos.x-9,self.pos.y-4,18,8));CombatVisuals.star(screen,p,12,self.color);smooth_draw132.circle(screen,(255,250,175),p,6)
        elif self.kind=='moon':
            d=self.heading;side=pygame.Vector2(-d.y,d.x);p=self.pos
            pts=[p+d*10+side*math.sin(i*math.pi/8)*9-d*(i/8)*16 for i in range(9)]
            pts+= [p+d*3+side*math.sin(i*math.pi/8)*5-d*(i/8)*16 for i in reversed(range(9))]
            smooth_draw132.line(screen,(86,38,138),p-d*24,p,5);smooth_draw132.polygon(screen,self.color,pts);smooth_draw132.polygon(screen,(230,202,255),pts,1)
        else:CombatVisuals.star(screen,self.pos,10,self.color)

class Sirius(Fighter):
    def __init__(self,x,y,team,name,human=False):
        super().__init__(x,y,team,name,human);self.shadow_inventory=ShadowInventory();self.shadow_controller=ShadowController(self);self.sirius_follow=False
    def charge_super(self,amount):
        if is_shadow(self) or not self.alive:return
        self.super_charge=min(100.,self.super_charge+amount*charge_scale(self))
    def charge_from_hit(self,amount):
        if is_shadow(self) or not self.alive:return
        self.charge_super(amount)
        if not hyper_on(self):self.hyper_charge=min(100.,self.hyper_charge+amount*.14*charge_scale(self))
    def _update74(self,dt,shots=None):
        super()._update74(dt,shots)
        if self.alive and not is_shadow(self):self.super_charge=min(100.,self.super_charge+75*dt*charge_scale(self))
    def _attack74(self,target,shots,fighters,bears):
        if not normal_attack_ready(self) or blocked63(self):return
        self.ammo-=1;self.attack_cooldown=SIRIUS_INTERVAL;self.heal_delay=3.;self.reveal=1.5;animate(self,target)
        shots.extend(SiriusShot(self,target,k,self.damage*hyper_damage(self)) for k in ('moon','bomb'))
    def _super74(self,target,shots,fighters,bears):
        if is_shadow(self) or blocked63(self) or self.super_charge<100 or not sirius_ready(self):return
        self.shadow_controller.spawn(self.shadow_inventory.stock,fighters,bears,self.facing5 if self.sirius_follow else direction(self.pos,target))
        self.shadow_controller.command(target,self.sirius_follow);self.super_charge=0.;animate(self,target,True)
    def _gadget74(self,target,bears,fighters=None):
        if is_shadow(self) or blocked63(self) or self.gadget_cd>0:return
        if self.gadget_choice==0:current_new_shots.append(SiriusShot(self,target,'gadget'))
        elif self.shadow_controller.living():self.shadow_controller.recall(fighters if fighters is not None else active_fighters,bears)
        else:return
        self.gadget_cd=gadget_cooldown(self)
    def _hurt74(self,damage,attacker=None):
        actual=super()._hurt74(damage,attacker)
        if not self.alive:self.shadow_controller.clear();self.shadow_inventory.clear()
        return actual
    def _draw74(self):
        super()._draw74()
        if self.alive and not is_shadow(self):
            x,y=self.pos.x+32,self.pos.y-self.jump_height-50
            draw_text(str(len(self.shadow_inventory.stock)),x,y,PURPLE,SMALL,True)
            for i in range(4):smooth_draw132.rect(screen,PURPLE if i<self.shadow_inventory.hits else (65,45,83),(x-12+i*6,y+9,5,4))
            if not sirius_ready(self):smooth_draw132.circle(screen,(110,105,125),(round(x),round(y+22)),5,2)

def tick_shadow_ai(s,dt,fighters,bears,shots,obstacles):
    global _ai_running68
    old=_ai_running68;_ai_running68=True
    try:s.shadow_controller_ref.tick_unit(s,dt,fighters,bears,shots,obstacles)
    finally:_ai_running68=old

def ai_sirius(bot,fighters,bears,dt,obstacles,shots):
    if blocked63(bot):return
    e=get_target(bot,fighters,bears);living=bot.shadow_controller.living()
    if bot.gadget_cd<=0:
        if bot.gadget_choice==1 and living and any(s.hp<s.max_hp*.55 for s in living):bot.use_gadget(bot.pos,bears,fighters)
        elif bot.gadget_choice==0 and e is not None and shadow_spec(e) is not None and bot.pos.distance_to(e.pos)<=260.1 and not wall_blocks(bot.pos,e.pos,obstacles):bot.use_gadget(lead68(bot,e,SIRIUS_GADGET_SPEED),bears,fighters)
    if bot.super_charge>=100 and sirius_ready(bot) and (bot.shadow_inventory.stock or e is not None):
        bot.sirius_follow=e is None;bot.use_super(e.pos if e is not None else bot.pos,shots,fighters,bears)
    if e is None:return search_for_enemy(bot,dt,obstacles)
    d=bot.pos.distance_to(e.pos)
    if d>175:bot_move_toward(bot,e.pos,dt,obstacles)
    elif d<85:bot_move_toward(bot,bot.pos+direction(e.pos,bot.pos)*85,dt,obstacles)
    if d<=SIRIUS_RANGE+e.radius and normal_attack_ready(bot):bot.attack(lead68(bot,e),shots,fighters,bears)

ROLES['시리우스']='컨트롤러'
GADGETS['시리우스']=[('스타 이즈 본','적 앞에 그림자 즉시 소환, 2초 20% 둔화, 탄속 325px/s'),('그림자 지배자','모든 그림자 순간이동 복귀 및 최대 HP 25% 회복')]
STAR_NAMES['시리우스']=('황혼 속 질주','칠흑의 별')
STAR_DESCRIPTIONS['시리우스']=('그림자 이동속도 +15%','그림자 일격 명중 수집량 2배')
# --- Doug / revive and linked attack components --------------------------------

# ===== src/components/revive.py =====
def revive_pending(f):
    return getattr(getattr(f,'revive_status',None),'pending',0)>0

def draw_hotdog(pos,angle=0,size=18):
    # Cached food sprite, used for the projectile, buff icon and revive marker.
    img=hotdog_sprite(size,round(angle/10)*10%360)
    screen.blit(img,img.get_rect(center=(round(pos[0]),round(pos[1]))))

@lru_cache(maxsize=160)
def hotdog_sprite(size,angle):
    w=max(8,int(size*2));h=max(6,int(size*.85));img=pygame.Surface((w+4,h+4),pygame.SRCALPHA)
    draw134.ellipse(img,(91,49,36),(0,0,w+4,h+4));draw134.ellipse(img,(245,178,81),(2,2,w,h))
    draw134.ellipse(img,(183,57,39),(4,3,w-4,max(3,h-2)))
    pts=[(5+i*(w-6)/6, h*.5+2+(1 if i%2 else -1)*h*.18) for i in range(7)]
    draw134.lines(img,(255,224,58),False,pts,max(1,h//6))
    return pygame.transform.rotate(img,-angle)

def draw_doug_revive_transition(pending):
    elapsed=2.-pending
    if not 0<=elapsed<.8:return
    u=elapsed/.8;v=battle_view();size=max(65,int(v.w*.24));x=v.left-size*1.4+(v.w+size*2.8)*u;y=v.centery
    for i in range(5):
        xx=x-45-i*36;yy=y+(-1)**i*(16+i*7)
        smooth_draw132.line(screen,(255,218,104),(xx-35,yy),(xx,yy),max(2,6-i))
    draw_hotdog((x,y),-15,size)
    draw_text('부활 준비 중!',v.centerx,v.bottom-55,(255,232,143),BIG,True)

class ReviveStatus:
    def __init__(self):self.clear()
    def clear(self):
        self.mark=0.;self.pending=0.;self.source=None;self.enhanced=False;self.link=None;self.anchor=None
        self.mark_cycle=None;self.link_cycle=None;self.links={};self.pending_links={}
    @staticmethod
    def valid_link(source,cycle):
        return source is not None and source.alive and hyper_on(source) and cycle==getattr(source,'hyper_cycle',0)
    def sync_links(self):
        self.links={source:cycle for source,cycle in self.links.items() if self.valid_link(source,cycle)}
        self.link=next(reversed(self.links),None);self.link_cycle=self.links.get(self.link)
    def apply(self,source,enhanced,cycle=None):
        if self.pending>0:return
        self.mark=5.;self.source=source;self.enhanced=bool(enhanced)
        self.mark_cycle=getattr(source,'hyper_cycle',0) if cycle is None else cycle
    def link_active(self,recipient,source=None):
        if not recipient.alive:return False
        if source is not None:return source in self.links and self.valid_link(source,self.links[source])
        return any(self.valid_link(s,c) for s,c in self.links.items())
    def link_on_hit(self,recipient,source,enhanced,cycle=None):
        if self.pending>0:return
        self.apply(source,enhanced,cycle)
        if enhanced and source is not recipient and source.alive and hyper_on(source) and self.mark_cycle==getattr(source,'hyper_cycle',0):
            self.links[source]=self.mark_cycle;self.sync_links()
    def begin(self,f):
        if self.mark<=0 or is_shadow(f):return
        self.mark=0.;self.pending=2.;self.anchor=f.pos.copy();self.pending_links=dict(self.links);self.links.clear();self.link=None;self.link_cycle=None
        if active_ball is not None and active_ball.owner is f:
            drop_knocked_ball(f);active_ball.pos=f.pos.copy()
        cancel_for_float(f)
        add_effect(f.pos,35,(255,204,65),.35,4)
    def tick(self,f,dt,obstacles):
        if self.pending>0:
            self.pending=max(0.,self.pending-dt)
            if self.pending>1e-8:return
            self.pending=0.;source=self.source;enhanced=self.enhanced;cycle=self.mark_cycle
            f.pos=recover_actor_position(self.anchor,movement_radius(f),obstacles)
            f.hp=f.max_hp*recovery_scale(f);f.ammo=ammo_capacity(f);f.alive=True;f.reload_timer=0.;f.attack_cooldown=0.
            f.heal_delay=0.;f.stun_timer=0.;f.silence_timer=0.;f.slow_timer=0.;f.burn_timer=0.;f.knockback_timer=0.
            f.jump_timer=0.;f.jump_height=0.;f.jump_landing_pending=False;f.invulnerable_timer=0.;f.respawn_protection=0.
            f.dash_timer=0.;f.dash_damage=0.;f.shield_timer=0.;reset_respawn_motion(f)
            previous_links=self.pending_links.copy();self.clear();self.links=previous_links
            if source is not None and source is not f and source.alive:
                if enhanced and self.valid_link(source,cycle):self.links[source]=cycle
                if source.star==0:source.doug_heal(source,source.max_hp,self_heal=True)
            add_effect(f.pos,45,(132,255,128),.45,5);add_popup(f.pos,'부활!',(134,255,151))
        elif self.mark>0:
            self.mark=max(0.,self.mark-dt)
            if self.mark<=0:self.source=None;self.enhanced=False
        if self.links:self.sync_links()
        elif self.link is not None:self.link=None;self.link_cycle=None
    def draw(self,f):
        pos=self.anchor if self.anchor is not None else f.pos
        phase=pygame.time.get_ticks()*.008
        smooth_draw132.circle(screen,(255,205,73),pos,30,2)
        draw134.arc(screen,(255,247,180),(pos.x-32,pos.y-32,64,64),-math.pi/2,-math.pi/2+math.tau*clamp(1-self.pending/2,0,1),4)
        draw_hotdog(pos+pygame.Vector2(0,-8-abs(math.sin(phase))*5),-15,19)
        draw_text(f'{self.pending:.1f}',pos.x,pos.y+26,YELLOW,SMALL,True)

# ===== src/brawlers/doug.py =====
class DougHotdog:
    def __init__(self,owner,target):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.launch_heading=direction(owner.pos,target);self.vel=self.launch_heading*450.
        self.radius=DOUG_SUPER_RADIUS;self.life=DOUG_SUPER_RANGE/450.;self.enhanced=hyper_on(owner);self.hyper_cycle=owner.hyper_cycle;self.homing_target=None
    def update(self,dt,obstacles,fighters,bears):
        step=min(dt,self.life);self.life-=step
        allies=[f for f in fighters if f is not self.owner and f.alive and f.team==self.team and not is_shadow(f) and (not isinstance(f,TrainingRobot) or isinstance(f,SupportTrainingRobot) and not f.shooter)]
        self.vel=HomingComponent.steer(self,step,allies,obstacles,True)
        a=self.pos;b=a+self.vel*step;hit=None;best=2.
        for f in allies:
            t=segment_circle_entry(a,b,f.pos.x,f.pos.y,self.radius+f.radius)
            if t is not None and t<best:best=t;hit=f
        if hit is not None:
            self.pos=a.lerp(b,best);hit.revive_status.link_on_hit(hit,self.owner,self.enhanced,self.hyper_cycle);add_effect(hit.pos,34,YELLOW,.3,4);return False
        self.pos=b
        return self.life>1e-8 and ARENA.collidepoint(b)
    def draw(self):draw_hotdog(self.pos,self.vel.as_polar()[1],18)

class DougPulse(Effect):
    def __init__(self,pos,color):super().__init__(pos,DOUG_RANGE,color,.36,4)
    def draw(self):
        t=clamp(1-self.life/self.max_life,0,1);r=max(1,round(self.radius*(.3+.7*t)))
        smooth_draw132.circle(screen,self.color,self.pos,r,4)
        smooth_draw132.circle(screen,(255,218,109),self.pos,max(1,r-9),2)
        for i in range(6):
            q=self.pos+pygame.Vector2(r*.82,0).rotate(i*60+t*24)
            draw_hotdog(q,i*60,6)

class Doug(Fighter):
    def doug_heal(self,target,amount,self_heal=False):
        if not target.alive:return 0.
        actual=heal_fighter(target,amount,source=self)
        if not is_shadow(self) and self.alive:self.charge_super(actual*(DOUG_SELF_CHARGE if self_heal else DOUG_HEAL_CHARGE))
        return actual
    def _attack74(self,target,shots,fighters,bears):
        if not normal_attack_ready(self) or blocked63(self):return
        self.ammo-=1;self.attack_cooldown=DOUG_INTERVAL;self.heal_delay=3.;self.reveal=1.5;animate(self,target)
        buff=self.doug_buff if not is_shadow(self) else 0;self.doug_buff=0
        damage=0. if buff==1 else self.damage*hyper_damage(self)*(2 if buff==2 else 1)
        healing=0. if buff==2 else 1200.*(shadow_scale(self)/summon_scale(self.shadow_owner) if is_shadow(self) else 1.)*(2 if buff==1 else 1)
        actors=list(dict.fromkeys([self,*fighters,*bears]))
        origins=[self]+[f for f in fighters if f is not self and f.revive_status.link_active(f,self)]
        for origin in origins:
            if len(current_effects)<160:current_effects.append(DougPulse(origin.pos,(107,241,139) if buff==1 else (255,110,83) if buff==2 else (255,199,74)))
            for f in actors:
                # Only Doug's original pulse excludes its caster; a linked ally's
                # pulse heals both its emitter and Doug if they are in range.
                if (origin is self and f is self) or not f.alive or not area_contains(origin.pos,DOUG_RANGE,f.pos,f.radius):continue
                if f.team==self.team:
                    if healing>0:self.doug_heal(f,healing,self_heal=(f is self))
                elif damage>0 and f.hurt(damage,self)>0:normal_charge(self,21.)
            if damage>0:
                for o in active_objectives:
                    if objective_area_contains(origin.pos,DOUG_RANGE,o):area_objective(self,o,damage)
                damage_devices_area(self,origin.pos,DOUG_RANGE,damage)
        if self.star==1 and not is_shadow(self):self.doug_heal(self,480.,True)
    def _super74(self,target,shots,fighters,bears):
        if blocked63(self) or is_shadow(self) or self.super_charge<100:return
        self.super_charge=0.;animate(self,target,True)
        if self.pos.distance_squared_to(target)<=1e-8:self.revive_status.apply(self,hyper_on(self))
        else:shots.append(DougHotdog(self,target))
    def _gadget74(self,target,bears,fighters=None):
        if blocked63(self) or is_shadow(self) or self.gadget_cd>0 or self.doug_buff:return
        self.doug_buff=self.gadget_choice+1;self.gadget_cd=gadget_cooldown(self)
    def _draw74(self):
        super()._draw74()
        if self.alive and self.doug_buff:smooth_draw132.circle(screen,(87,242,128) if self.doug_buff==1 else (255,100,68),self.pos,26,2)

def ai_doug(bot,fighters,bears,dt,obstacles,shots):
    if blocked63(bot):return
    allies=[a for a in fighters+bears if a.alive and not is_shadow(a) and a.team==bot.team and a is not bot]
    injured=[a for a in allies if a.hp<a.max_hp*.85]
    ally=min(injured,key=lambda a:bot.pos.distance_squared_to(a.pos),default=None)
    enemy=get_target(bot,fighters,bears)
    near_enemy=enemy is not None and area_contains(bot.pos,DOUG_RANGE,enemy.pos,enemy.radius)
    near_ally=any(area_contains(bot.pos,DOUG_RANGE,a.pos,a.radius) for a in injured)
    if bot.super_charge>=100:
        candidate=min((a for a in injured if a in fighters and a.revive_status.mark<=0 and a.hp<a.max_hp*.3 and bot.pos.distance_to(a.pos)<=DOUG_SUPER_RANGE),key=lambda a:a.hp/a.max_hp,default=None)
        if bot.hp<bot.max_hp*.3 and bot.revive_status.mark<=0:bot.use_super(bot.pos,shots,fighters,bears)
        elif candidate is not None:bot.use_super(candidate.pos,shots,fighters,bears)
    if normal_attack_ready(bot):
        if bot.gadget_cd<=0 and ((bot.gadget_choice==0 and near_ally and any(a.max_hp-a.hp>=1200 and area_contains(bot.pos,DOUG_RANGE,a.pos,a.radius) for a in injured)) or (bot.gadget_choice==1 and near_enemy)):bot.use_gadget(bot.pos,bears,fighters)
        if near_enemy or near_ally or (bot.star==1 and bot.hp<bot.max_hp-480 and bot.ammo>=2):bot.attack(bot.pos,shots,fighters,bears)
    if ally is not None and not near_ally:bot_move_toward(bot,ally.pos,dt,obstacles)
    elif enemy is not None and not near_enemy:bot_move_toward(bot,enemy.pos,dt,obstacles)
    elif enemy is None and ally is None:search_for_enemy(bot,dt,obstacles)

ROLES['더그']='서포터'
GADGETS['더그']=[('더블 소시지','다음 평타 회복 2배, 피해 없음'),('추가 머스터드','다음 평타 피해 2배, 회복 없음')]
STAR_NAMES['더그']=('패스트푸드','셀프 서비스')
STAR_DESCRIPTIONS['더그']=('아군 부활 성공 시 자신 최대 HP 회복','평타 사용 시 자신 480 회복')


# Original super icons retained; Chester body is drawn in revised_brawler_art.
import base64 as _asset_base64
import io as _asset_io
_CHESTER_ICONS = ('iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAcrUlEQVR42u2bebRlV13nP7+99znnzu/dN9Z79aoqVZWqpBKSCAlG7EQgCAlpUNs0oDi13UvRtltaaFnBAZul4hBmtYGwunFJNxgRlEGTYAIyJQTIWEkNqTE1vXm645n23v3HuVWppBJNEFBXs+86671Vdd8+e3/3b/z+fhu+O/7/HvLtfsHPQ7BjcrJZzsxWXS1dEORuZsVmk0nIiEFFYQ5KVKLyfKUsMq8VJ/re7e+zduTATHf15nvJ/tUB4EG9d3rLZXFgr7GEV5fz4FLj4s0u6uuKT7Ha40ODFiG0Di2ePDfkVpNkHnJtcx0c6yn1UIT6knH9z3351KmHPgb2XzQA/2vDhvG2Ma+wefBjoK/U0dpQOfKUgjLDo4qw3iOs5ITVEmG5hAgobxGXkyWauOdJepb+Sk43Dml3FWmi6Cf5Orp8j9f+z9eXFz7ze53O4r8oAN6+c2rM9rOfCpz5eSPuwmo5oFzWjEynNKeE5oYaQxsqVCfK+LEaulpBaw3eAw5vHT7JIMlgrU13ucfSbI+lBc/syZT1RUvSEpJc8F7v05m/Oc/dh//77OzSPysAvwVqeGbLa2yYvVnTv6RsHBPTEVMbNVNbatQuGqOybZTy+DBUQvA5oEAEvCsel4OoYiXWgleAwiee3npC5+BJlg7MsXC4x/zhlHhRkceQ5WZ3LqXfW/5Pj93y1rfivuMA/H5zanOprN6WB/a1JdOTmQnL5h0Vxi6eYejiaWqbhlDNCJQFb8GAcxax4PMMnEfEg7eIOm07PCIa7+qID8EA3uLijJUja/TuP8z8/ac4cjJlebaMzZo+tflHsqT1azeurh77jgHwnvEN14Wm9M5cZbtKEynbtgmbdlbYcMVW6hdugboGk+HFIlkfeiuQrEGeYWOF9wqh2DzOoZUiV57cCF4H6KCBiZqosATKFMuUCPqWzoGTnLxnN3P7HY8+rOita9B6r2TpG14/N3fbtx2At23a9AuhBH9YSTr1yS2eLVdETF0+xPjzdqKbwyiJwXUha+OTLrbfg7SHzvqItyAhSAnEgbQLcXdVnHI4sXgFziu0ChEpI7qMrtSh2gRVB9G41hwL9x/jxBc6HHs4ZeFUgvO6Tebf9Etzc+9/NvvRz+bL754Zf1Ok8psClZc3n6fZ+r1Vzr9+O2PP34yqCiIJ9BaxS0eRtVO47jqSJSjvENGgFKIEvB7YAgvi8UqhlEMr0FowCjQOlcVIvw1pizhrgSi0FqhF1Gc2UqtUKPfa+Dhlab0TVXxw7Q9Xm8mnuq2vfMsBeMfM9K8a4rdVTDe44PwKO65qsPm6XdQumMJri09a+JXj0F5G5R3EW0QrEI3IaUFTCOosuTMgFUQ1kLhOZ6nE8omQ1myV3koZyaqE0TASBhjXIu2uYOMuGkHCKtHYMI3pKnl/BeUU7bVMZ+gXXzs+Ht+6unrXt0wF3rlpwy8ERr3X5mvBZRc22HnVCBPXnoeZHIWsD8kitjNfnLZ4vHdFOHTWK8QXAJz5J6li0wqzB3vsfWCRI492ac1n9FoK5Spok1Orp4xPBWzaUWPHZU3Gd9QhaJORYmobUI1xMBHxyR6HP/MQh+/psm9/TKDGM5cEv/yGuf3v/ycD8NbzZq4dEvdx8nZ14+Yq3/P9Y2x+5SaCrQF0HX52DuWWIMzwEuBROH96codgi5d4BQ5EQrDDHHwo5u7PnWLvnhapazA5uZnt5+9iYmyaQJXwNmdu7hgHDzzC0twR6uU2F182wgtePs3kTk1Oi7xUwdSmMZUxktklTn7sAHsfyDhwyKHdcLeXJzfcOHvo9m8agN8f2TgTRuXPVrXbNTnSYeuVAVtfs4v6hSPQPUW+tITKcpRyoBwe/6QpPUiG9wKUEBeSrla5+9MLfPHzq8SmyUXXXc/zXvkqzn/OcwibQ6AH9sF5yHPiVov9993Nw7d8iCOfvYdmvcNVN4xx6UuHSNUKlBuEje1IaYh0T4ujtz7Cffe2OXHKo4W92tRf9vqDB088axvwKtBbRhp/Ekp0TSXqc95zqmx92VaGLx2B3hL56jy4DG3Ay+mNF494X8AgUvx0CiUN2vNV/uqPD3HvF1tsueJ6Xn3TO7j6Z3+W8fN3oCsV0IMgSQAlYDSmVmPDjgu49GU/ysadl3D8/v08cscjJN2cLReOgqyRpR1MVMFMbERchqyv0Vpok3b9eCzBZHN9/ZN7HtfJZwbAT09N/HhF5b8JTm07X7H56nGmrr0Uny+QLx5FbIaWwp+LH5y7nBYrD3gcOYJGXI3W8Qp/9T8Ps/8Ry/f9zH/lhpv+gObOGZyyCEHxt080G3gKW+K9RwLDyEU7uODq7+fUoyf5xp0P4CRn5yXjYHOs6yG1iMrEGPnKCmo9Y2U+IZfg4g3N8oE71ru7nzEAN07XR2um9CHj0snpacO27xHOe8XF6GFFuvIY1i6hRQ/WWnwGB35G9xFBlULE1YlXJrntg/s4+LDi6v/8Rq57y42oegWLRTCAHkhKAYLX4AW8CE7AiceKwyOUxiY4/4p/w8F7H+TI1/dTK9fYuL0KvoPNWlAbpjI0Qf/EIvm6pd+xyiO7XlQbuuXOdrv/jAC4YbjxulKgfgqVc8FFio1XjdK4bBP5+hy6v4QhRVwJEfc4AF6DlSLYUU3y9VGOPaJ5+Mst7vrUCfbvjrn05dfz8t/+XSgbEI/4EEEXgd4ZBGWgBo8DW0CqEQTlhGCkweadF7H77+7m5J5T7Lx0hMqoJo2XsEooTW0k6/TJl/vMz3XAlcaNmNnb262v/qMAvH2KsVAP/bHN0/GpScPmiw3TL3sOysS41ZOYvI3kIJRB7MDH5wP1r5N2K+z+whq3f/g4X/h0h/17Q9LyDNPf/wL+7ZvfRGl6ClEaQSEiA5U/a+NKOPujBo8RKSAYfLU2M03e7rP/jr/HBIrznjtCbjqI7RKEitLQCL2THdYXE3rrgpZwy49MTdzymeXl3tn7Nef6hckf0jq8MFEZG6cNQzsnCYYC4uUjBJLgBUR5UMlAaQtLDwEnH8257ZZjHNyT02ju5OqfuIGt1/0gYzs309gwDmIe9w7fgoT0+a++gfv+8kM8/I3DXHZ1mZELItK8j1tbIBwapratxtThHksL62gXXJh28lcCH3paCfgL0L3m9O/j/fZaw7L9As3GF21GV1oQLyJigSJ8FfGIF7xziG/ywBczPv7+Q6wu1njBj/8X/v1NN7Hr1T9Mc+smokZjIN4elH6Cx/imsxYHQb3G0qEjHL77a2zeqNlwfhV0jMotojWmXKV7ZI3lhYQsduKVqdRarY+c7RHU2XOujU9f4p2+MrU5Yw1LNFkjnCpj+3MEJHifDoySonB0DpEKu7/u+MT/PU5a2c5PvPuDXP8/fpvG1vNw5HhS8Cn4DK/cwNK5xy3eNzmcAm8MF131UoSIuf1tXFdTKJcj6y5Q2limOVVhfKKGVxbr3ZUvnJ6+5Ox5ngBAHKmXiPENbRKak4poewNlu0gvAStor4oXeI1YDWqc1f3j3PG/D5KVz+cn3/1+zn/lj0AoOOsQL4iXQeIzyAMej4UH2uDAPREKL08Skn9AUMZ37WRoZAMLs57+kkHlZVAKbB/luwTbGzRHFEoytLgGAS95SgA+cDlBrv0PICnVklAd1gzN1PFxq3BSXiNOFZtCgQ+wrTJ3ffIQa8tlbviFX2H71S8u8gDvUMoXxk30gPHRT7Gr0xa/kKe12XmWT5x8RopxWgaDSkS93mS9ndFa6YMPwQtGK2xvjfqWIWpDQqVs8C4nyd0PfODyy4NzAGitVpsOf0nuc0plRbliqJQ02P4TRdVLweX5gJMPr/Dw7llmrvhevueGHx2ohDzNqT3dcUqRFucd7vjDd3HqgUeeFf+sjUZrhXeOTqddzOccgsdlPapVS2M0olwr4USB55LWiRPNcwCwae08J2yyPqNWD6g2QggsznYL8uLJI4HDDyyRxGWe+8OvwoyMnhX/y+Mh7elN+sHDucYMHAdu/Qy7P/ZxSk49Kz7He491FgTSLBlMWBhn73OsaqNLGeVqiBdBi9mk4LxzAKh5uSB0yojzVKqGWt2gdXp6hecIYLaWs3wyI6qMsfWSS3DPhJcUX8QMPsf7wV8I9A4/xmff9UeQxmRZ+kxrDwCkSUqn3cFoMyBb/JlXiUvx2TrlslCqKqzLMZEx5bJccA4A2rrN+KDQV5WgVYLKWqjTRuwJrw7oLhtarYDy6AaaUxPYJ9Qs1JOe09JwOm5wOJvivQVn+fv3f5D23gOUjMbmBZDeFznA0wNQzNU6cYK40yEMI5QMABggq70ltDlRCUzUA5XibYJOO5vPtQGBmXDaIdoTGYMKFOTpIMw9S3RFwHmStS5JnKNNiIpCDPoZODWFp0h3tXg0nj233srdn/gEkThyl+Cte4bCX9iTg9+4n7jTolIRompYZJS+gEjhEe9xWLwUaiKuxLobnjg3ElR2RHyAQggCMzB0T7Ml74njGOcdWZaS9fuAxXhVMALy9GJrUXgUgfb0Dh3k9re/g0bSI1Apuc/J0s4zA8ALbqXF0c99nnKoqdcc1VpQpNHucVOEdTjnzpgiqzVey8g5EhC6pKQGupnnljzLnsKCn3WWRlEqRbTbbZaWl4rIXRQi6h/UW1tYAUhz7rz5ZtK9+xnFMbWhCSrDZp1nHBke/+o3WH7gQeolw8hISLUaFnHF2cv1Du8dSkBh8VjAlc4BQIiKtNRBnuW4tODsi0THDZaeDeJ+S1AqUy5H+FaLw/c/hME8KcB56mjWACXg8Ofv4Bt/8TeURLNhuszIWBlByJL48WAIKQTRORwZjhzc4+Z2cfY4cXeN5rCnMZkSVLNijWe+IaDUoAJXZJ7KWsLcnxsI5ZRj7QKUU7hMQ+LAnh2yumLzqsj6WqtVlpfaZGnC4d17cQOJceeYan8GDQG0g+TkY3z27e+imkJlJGDz9jJa9dEqJM+zgYmziNjCm6pCn4tDcFhfzNjcPI410BjKqW6AcJhijfK4yOOFNM6xWYD3Bu8z0qQXP0U26Fc8HmshSyHPPN5qQOMRlNLgNGQllg8FfOkzx2jndV7+pl/i4p/8SSQIBvv15yQvhTUvaDPJcr74vj/h1IMPMz5WZecFIcONjPWWI8s8mU2BDI2DNCXr9OmeOMm+PXvZ9PznsXHbhajTrFmgMUYj5DSaQ2BU8f7T9JRXuMwT93LSJMR7jYQhgQlXWHwSANqWFpLA452n183odR2276BkyJVDowicwfZKfP22o8yd8lz/W7/Kc1//S4AqTkVAJxn3f+wv2XTFLsZ2XTYQ4wFDJIoDn/8sX/3wRxkKHRs3WEYmWwRjAcx7IgnxKyssfe3LHHpoD4u79zH7yAEWDp+kuXU7l151dSHVp2OxXofcWhBFYMyT1M4DGptClghxbBEf4XIhyv3CORKQS35M8IiE9HopaQLddkq9GaFUOjjAiM58xokDLZrbtnHhq36kiBsyj0ZwAUgUMLv/ALe974/4obf8Jhdfdz1KGTye3uIst77nXRirqTUs22cUjYmM8nkN8kfbDEUV7vvE3/Dgx/+afquDdZZyGJGhufa//SKVmU046xFdiNfxQ4dwNsejyLO8yANOu23xoBTtlT5xz9JaT3G+jBchM+7YOTYgCZP9VtIcEfoxZHFEf96iXIb2Mdp6sFXWZxVxfwgZmUJVgoFtOD1T4XsmLruI1mPH+cTrb+Sjb/412nOHkazNHTe9l/n7HiEM19l6YUA0tsTE1hAJEnQtxdsFzEKLStsybEKGqxU6tsulr7iG7S99MQ4hlUHdoZdw6p77URJTqUtBM/izTY5AGpDNauJWQNIP0BocSZ5ot/8cCYgkOypeH9dGbe2nnrn5lOiUZ/yScpHZOQvOY1OP1obZ2QWWDuxn4/eOkGp1ljExjGyaoTE0xPB6lwN/9hH+9L57eN6V38fBv/4kzdCycUozsVEzsrVCeSQgixXVIcuO5zRYPuKJTIYtG+bWYqKNU1z9y7+IL0U4IBDQAkfv/hpHvnIXwxVPY1gRhgp8ViRWKMDgEk284OmsapK04GKM+OMi4dFzJKDRnFkVZ3djPKkYllc0cTskXhKESuFfVYalRa2awtoid77vg2TtZbQUrvI0iblheoZKtUrsMhqiiB84wFc/8H9Q7VVGajE7tw9TaXhGp4fIJScowciEZnwm4aIrQp575QTVWs5qd40X/cTPMHzh5ZzOSrQ43MoSt9/8PgKXMjkRYuoWVVJFhiZ5oQIuIG5Z+h1Fa33g0XHkzu9uNJur5wDwunvvzbSTL1qEPAhZXyuRtEssH+mCKw/EPCWqxIyNaca059Cdn+ev3/Lb5MdPoFAFw+ugMjLK8MQ4LkpoTodEpR6R6jBkuuzaVqVe67FxWxMpWwgcTmI2nV9neodjaGqJlXydR4+sMH7x83nea/8DOYoACADXWeFvf+ctzH3py5S9ZWq6zPCGAF01eOkDcREO6wpzx1fotRVL8xmIIsfh4Yuvu/fe7ClJ0Uqi7lwLaWlFI+5rFucyGpNCupwTjgWgoDFaYmLM024obMuy72OfZvG+/Vz+06/hwpdcw1BtFIxm+9bzWHzoNnbsHKG/ISBb7jA9UqE01mVq+ziVMU1ORm4dkTKISZm6YAI3HvGlu0+y4sb4uTf+OpXxiSK2CSA9eJjb3/129n7qrxhVjonJgOZozsh0DRXZgQss3F+8mtI+mbI0F9LvAhFYfCvM7J1Pywr/3eKp3S+obLwnwL/UKs3ComdyrcrK/hYbGsP4sqM21WR0co7wonGShxdwrZSVQ/v427f+Ll/54/ezaeMMkxummD3wKIFpYHzO9LTBj0VIqY2Zyahsy0Dlg/hAYzEY0fi0wkN3J5w4knP5q1/BluuuBiyu3WHPbZ/i7j/9ECu7H2EsCggrLXbsqjE86aiOKJAWYkvgDfgS7QNdguVxZo/20SZAhRqn1D13HT21+2kB+BjYF1r/5yL+B73ystbqc+qUY6iZM7IaE1QMesgzfnGdzlqHi543hDm0wOx8gs0asLzI4flTHLIeJUJgAFFs3DFGxiqq5qmPD6NC8NYOPFWOJ0F0g85Szr49K5SHp3jBNS/h6N9/meN33ceeO7/C3KH9WNulUfJUIsf2nWOY2ioT529ClfIBARCBL9OZy1g+kbEwp1jvJEgQ4az1WZJ+9Mm9hufUBQLb+lRimvu0+F1OhZx4rMfMZI1Te9aYqTcxwznVHSVmfMjxB1fYVR5j06ac+ZMxnbWcbrdHlmUohInJUco1S33KQL2CDTLEabwtfLSS027b4T20W228VdDK+ORb/oDV3hq9bpuKE+qAVBLGJxTP2VInqK0ysqNBeUTjdYzXGiURtmeY2z9He6XJwWMtbBQQKIW1bl/fdj/95P2eA8DrZjtL79kyejPi3iUEpD3hxCEhKNVYeLTD1GUVct1heGsVpavM71mhGmjG61XyuEyaV0jTFIVQrVcJa2u4UkjfpOQqp+oU+ux82UfgIwSD8y0kjFG5IVlYIZQegUkJQ894OWDTTJ2JKUtQm2dka5X6piqZ7oDxeK0xEjB3ZJHuguXQvjVW2iGqrNHe4zNufutsZ+kfBQCgm2UfboT657Soi7wKOXKkR2NkFF1dpzIMw9tqeOnT2BpSb47TOtWjv2TJ1jr0e32qgzhE13tM7azhdQ/xoF1QFFOeQC2cjt4cARnnb65guglxd51KTVEfDmkMVxitVdFqDTPSorkzojZRwTqwkUcHQiA15g/EzO6ztOYqzJ5qoU2JAIvN2BN7/+Fn1SDx7onR1xKV/wwfaJyhFMVcfEXI8MwCWy8fo7olAlKchTROkb7B9MrYNCNLEzwOMyyEdY3N88ezZKVQ/nGC2fkAwRP6jGReOHlfB9ev4vEolSMqRWlLUA5obBmiOi24WoxzBqUiXDUlVBHxYymHvp6yeKLGvt2rxH2FMuBzb22ifvqNC7MfeVb9AfVuf8+men1HRHipx5PblNX1BcbHG/TWutSqJYJKFVyO9TmpS9CRQzc0ZsgQNjRiPM7bJ8Is8kSyGIUCtLeYsExUrZHYFBtmhENCfbLEyPZhRnYGROMOTEqOxQYgFU+Ione0y+L9a7RX6+zevUS/Z1AqQHuLTdxH716Y/51n3SCxB/z3BcHXKpF+eaD0uFcZaZ7SWRUa1TrZ+gKVUplgqIYyGRIUqXDuCkKi+PgzVR45C4CzGXKRgik83VIRVDVD0xVGNkcMzxgqG8AMxVjdx5GQ+kHdL4oIxdA50mbx/g6d5RF2715jdU0jvoIWj/PZ3jju/sx7+/n6N9Um94V+v3VNtX5QxP87jQqRgF4vI27nNEuepN+m1AgJh0OMUWhfECrKqjNtE4IfdJEUpW3/JMKw+H/BAVZZnM5xQY4PHD7IsSbBiiX1ZawYlFZEpTLaRqwdXGf5wRa91Unu3Z2ytORQVFDe4HDdXCf/8U2z7fv/SX2Cn+20Dr20Vl0pa64F0Zk29DqO1SVHtTZBHscol1GuG6jkKF3UDp1VWJUikmKcRztBOXDyFKzpoDQmnPXTexRuQKoHZBKijaVcq5OvG44+tMbSYWFxtsKDD3VptSo4B0YbtI4y5/WvvOHYqVu+JY2St7fb33hpvR5rzIu9VipTAUm/xPJCF5wib6WknZioEhFU6qBBaYcLYqyyeAz4EI/BKX9G4OWsxiI5XTcQj4grmqzxBd+AIQhLSFqmdcRy4r4VerNDHD8YsX9/myQpoyQCo8hF5Rnm19947MB7v6Wdore22ne9MKonTvEiHRgd+gDnYHWlTacFth+RLmVIH6LAoCoaXbJI4BBtcErhhKKvYNDm4b07w6D501y/dyAW58HoCsoM4eLCyp+8f4WlQ571hSoHH805fsThXQnBoMSRo7LE8Rs3Pnbopm9Lr/Df9VpfuapWWSyLe2Go8sgPeN64Kywv5STrGruWEy91sJ0UJYbQlNEmwkQGFQhKa7QISiuUVmhV/K61QhmDaE3gI5St0V9RLB3uMPvIGumRkO5SnSPHcvYfWWdl3SNEKA9GwHtpd5P8Db9x8th7vv3t8lvGr9Pi36mV2pXZAOdN4e5cn3IlYWoiYHI0pDohVMYN4TA0JgOiumDCECWCqAH2rihceO9I44ReNyaZT0hXHHE3xKZ12i3FwmzCyVM5nURQQU6gLMoK4kOcN3tzp97wxhOPffvb5c8ESlNTm6m4t+V56bVIKBkpWuVF4cFZtLeM1hQTowH1JlRrjqiSE5UVRmuUaJRSgCZ3jtTmZFlOljuyBLptzfqqYWVJ6HYhyWxB6YgCPDVv8S7zHec/Yl3wazfOzn7nLkycfWWmPjHzGhNFb1biLnGSYE9HeCKEaYS2Fh3EhEFOVPZEJQjDgGAg7lqFWKvopylxmhDHKXGck+ca70I8YXGLZFBU1YPKr839buXz31uenb3lrfwzXJl5Ymvd1Fjo1U8F2J8Xoy5MNcRaMK6EdgrI8T7Be4v3hWMT5/AiRfOIskXXkLMICqV00WEqHiUOEYXxIS53eFH7vLM3xy7/5780dc61udqG8azqX5FG+sf6xl8ZiB5Svuh7xlN4eRecqTAXZZ98QGSeLoc7lALlKVpxPeBlPfLhPWmS/HnedZ95fWfuX9a1uae6OPmOLWOXecw1oK42iktdlm2OdFU7o/G5HfQdeJyWoqKTW6wtRDwTa53zx7QyD2krXwodn5s/9diD/xRR/44CcPb4AJcHrckTTUO2tSrlC/JAzaTYycSrEQMRgSLJ8yS0rJR8MK+9O7Fa0vuTfv/I7PzM6s3cm/Hd8d3xbRv/D0Tj13KrF6YbAAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAe5ElEQVR42u2beZilV13nP+ecd7nvXWvfu6ur93TSHUKHAIFACBjiQMBlQIwiAyowOvOMojBAVAadQRBlkEGZMDqMgyKLqDHBQBIC2aNJutPdSe/dVV1dqb1u1d3f7Zwzf7zVnQ4dFxSUefR9nvepe+ve+55zvue3fn+/A/96/cu+xHd7gLez1x0enOkuwkTeeDuUJ8dqNhmMPdnjCOmrBIQxkUjjqgcLStoZa+UxCZNqbGH1HY+T/H8HwAdA9oxsvTxMm9d5QekaUrvHSdobHRUr10uJpUXkHJSQqDRFGE2qFRafOLGoSGjt+NOhlAfR5n5PJvc8MDt78Eugv6cB+P2hof7Qz7/WJLzJCPVCnJWK56WUckVKeSh2x7gli8r7ePkAhULYFGs1SShoNw1R26CbhloL1pqWqAOxppbK4K8M+vMyXbn95vnm0vcUAL+5fbhPdvSblfHf7oh4p++lVHpzFAYjKsMOPUNlugaLlAby0JVHBjmk42WDWwtWY6IU00mwazUa1TrVhRZLC5rlBUN9QdOuWuIEdCqOutb5dGrMZ39xbm75nxWAD4DsGhv/Ee0l75Mi2p1zLD0DsGFcMTgeUN45RHF8gKC/B3wFjgBjQAiQChBYk4LVCKGyz7AgLDZOaVc7NE7OsnhinpWTEYunQ1oLgjSExKpDxiv++sqZM1/4IJh/cgA+3D28MR/ID8WuvinntMVgv2F4W56BXX0MXDFCabwL6QfZYoUFsb44a8DyzGItgMQgkK5z/j0okAJMiu5o1k7Uaew7SfWpRabORszPOiRJ2SaO/Zxuuu9/7+rp6X8yAH67f+gGz8l9LJHJJcFAzOYJwciuMoMv3Ez39kEoxKSqg7IBdFJMexWVNMDEEKUAGK2x1mQqIARagMrnMI7EihJC5FF+DhnkwTpg89BOaZ6YYf7RIywd7vDUoZBGFIDKHQkT8673z8x89bsOwMeGNrzTcdzfUEmz1LdJsGmvz8iVXQxdtRWnqwhpDGkTq9fQ7TYmDCHu4NgEYS1CyOxB9twT7fmZGAxGCiweVrgI5aKCPDIog6yA8EHlsM2Q5f2nmX5gjmMH2ywvpGjhN9xIvOc/zs7/z29nPerb+fLHx/rf40v9UVcmwdCEw6arSmx/zTYGXrQZmReQNLDNKra5gq2tIDoNlA6Rwq6rgsjEWgjEufcX3ggUEoVFoZFpiA3rmE4d04mQrgJpEYFLYXyUoJQj6LSRiabebPluJF/9b0t90a3N2oPfcQA+MjbyblfGHyq4bXd8IsfWl1SY+De7KV86ipYptrmGrc6SNBexaQ0rIgDkuR0/J3JC/K2id+5zzv8FYS3GJKRhA6tjhNAIpQiG++geySNMG6kFtZVIWeG94tqunvDO2tpD3zEA/sfI0DtzSvymER136yVdbH5JD+Ov20GwsQfTXkPXZrCr87iJQsZ5lPJxchpsikAgpEDKC1ctnhOAb118JiUghUUSIUhIdUQStbA6QQbgDAYUhyro+hJxM2WpFkll89e+MhhYuqu58tg/GoAPbhp7dR77+0q3cgMbAja9oJtNN27HHfUR7QZicQ7VWSVZgifurHLfnctMHe9QzFeodHchZB4R54nbHoocwhWZ27OZd7Dn1EFeoArSAAaEzaCyFiFirLQZitaQxnVM0gLh4fVWKPQqCmshum2p1rRSxn/FS4PS4/e01079gwH4cM/oWJ7gj3IwMjpg2faCgPEbJyhs6UJU52HtNDatkjaH+OrvzvDI3RENM8zM4RonH5zDtV0sn/G4708Xefgvlpg62KHSnac8XADjZkbN5tChT9xRpJFLEjkIBNLxQOVBuCAUFgHGA+sirMCzMSJpE8UR0g3I9Q9RyHmoRpV6LaTR0V4hUHtv6O279avVav3bBuANoMZ7yr/j4l9XKaZsuCTHxus20H1FP7QWMfUZrK4j8TnyjQYP3rnGzuvfxI/+n8+wYc+VnDlwmn3f3M/RAws0Gv0MbXgBZyYbnNg/w+jQIO05nwP31HnoL6s8ckeDR+9e5fF7auy/p87+b9aYPBCzMi0h7CLnl3GLIIQBq1HESDQycx3ERqAcB3dsGEdoZK1JY6mDjpz+jmGwq7Z26+EL/M7fC4CfGB740bxMfxmr5fadLmNXdzP8ql0Is4Jdm8GkdZSU6HaOo4/EnDomueqH38im66+jb8dOdr3qWkLX53mveSOvft8HeMFPvo1CqciR2+9n/nCVhx6Y4eQpTZsN6O7LyI8+D69vJ5Q2kaghlhbgxP5Fnrx3mqkn1mg1HPoHB/AqFpE21tVFZkZWxySdBrLkkh/sQ6/UEdWUlYWYGOfSoe7Sibtr9UPPtU7nuf753pFSr6PUzehYjYy4DG4zjLxkI/gp8dICVjdQBGAlpA5JDNiUJFoDLDGGYOM4r//AfwNc0nWTJ7rLGFlgtelyyWveyvPf+HqGx8dQvQMQBJmRTFLQmmhpkaUzM0w++DCP3/EV7vzSPk7sX+EVb9jMpkuHgCpgESLBMwmOaZMsNLF9uxm4+jLWTj3G4IIlWYxUhLr5QyMjX3v/7OzKt65VPhcAg8p/c+DaXXgwMqHpvryCO1rENBaRnRaOBa0dsEVq80XOHq8TIun4XiZW1mQ6i8Kck7w44fC9j9GMNKMvuorXffQjjF37ctTEBJRLWNfBOg4EOXSxgDMxwdi113DNze/hHX/yRa7/2f/M7EwPX/7vRzh6nwAxloXYSIxQICWmXSeunsUf8el7/jD94y7KjfCs2BUI9ea/lwr85jB9nqp8Uqdx//Cgw8ZdLqM3XI6VIWn1aTwTIXSKcHyqJx1uveU4008H7PnBH+ead7yTXKmIkA4WgbQCK0Bgac2v8LWP34LbqJIvlxnbuwdpLbYdkrRqhKsrpM0WnjZZtrg+nxTwigXGr3khG7fs5uQDT3Lw4WMMDlfonfAwJiKReRLpg5TIuI3jSYLuPuL5BvWVkE7doqQaf/3Q0BduX1lp/+0qIAZfp5S3M5IJoyMOlR0DOEXorM6iiEBmLiypGx78k0XmZhyuf/cvcPXP/Dy4LhiLMOsPztw4FovfXWb8qiuYPH6Y+qHj/P6b3kKhq5vAc0h0QppqlHTp6u7B37aJoefvYtvVL6BvyxaEFIDDptfcwA8VuvjDn/kp7vjsMbqGtjGwFZS262MpMAlmdRGnu4/ilgpDkyHLi2vYhJ2dWngj8Jm/UQK+CKrdPfJhrN1SLGu2bFeMvmIckathOstIUgQGIVyqx2IO3d0m6N7ND3z4v0K5kGnUOVsrLMhnAh7lemy7ZBszf/0o4dIiie7Qaq0SVVfQ1Tqm1iSprtJcWODpp57i9Dfv54kv30rn7CQbdm7FqfSiraRrYgO5jmX/Hd8A02Trnh6UNEhSFBaJhThG5PO4uQK1k8ssL3TQoRUoP19sND53oUd4FgDf1z9yeaKCX0pN5I8Oxgzv7qL/6iF0exqVthHCYCVI7dA8FjN5SLPc1Gg0uUo/xXwFPAcrDYnMYnuZeXUA3K4uuroD9t91J5WcoKISAidGujGum5IvCqSM8GSM7xhM1GLmiSc4+eBDDG/dRGXjOFhB/9goR795P8uTJ9m6rZviAAjRQRiZOQdjsCbF6RsknmrQrFoaqxEWt397qfSXtzUa888NQE/lx3DcG4VsMrFN0PeiQbqGwTaXUGQJjQCElqxNdjg9FVNdbnP68Sc59NW7OPLNr9PX30vXli1oa5BCIGNNe2WNpNEhaTU4c99dTD5yLzvGi+zZk2doOGXTWI7xMY8NIw5Dg4LhAYXvW5JIY2OX2nyNfQ89wuYrr6AysgFVLtI5c5aphx5hpL+bwc1FUCEImUmhlKBTRL5Iq+3QnG0xN99B4PvKcU/eXqs9fJENuGUvbmvZvkyJmIIvKHRJKhtK0KmhbBafS0tm1AT4ecPEBo9wVdJqG2xjnrOPneHhPyox/tKX4nk5UIb9f/yHfP33/oC8TgFNfaWKZyxS1KEYk/ObKO2cT409C24noL8rx/BYhSOTEXPzgsbcMnd/6tO8+Xcuw/FKDF62C1fmWZlpYdpFpK+y0Pq8+TTYToPy+AD58jxe3iOqGTomftkte/d+4h2PP548C4D6aqFbYHdbm5ILJEHeIZ9zsSZcZ3PEedVGCfxBn+GehHB0hINHl0jiEGsMU088SXt6jvyOCWpP7OMbn/wY6ewqHSFJHFBIPGXpHcwxsqNAaWLwvLW0aUoaxsi6R2MhIV1osbdU4XSpw+FjKdMPPczyyUMM7boaIQzGGlrtJlGnRNBtsd+SYdm4SaHYT1ePTyFwCdcMArG7PjPTDSw+CwAdFzdJhw3YhGLJo1B2wUkxaQslAHNhyGAojfax1hsz9c05RNcwe19/PeVKNw984Tbu/tQtXPmmH+be3/oNmF2h4ipSP8W4MQOBYNtYD8WeJoXhIqrUzqZhLRiN0+3RcbpZnKwzdWweP6qxZWQrtZ6I00+v8PAtn+HFNxn2fflWpBQ4jkMaRyBlFiqv2zcLWBsjnAZeoPF9hbUWYeUGjdl0EQBFK3akRjqJ1eQLDsWSg5IhRqdcFEZbAS148sASsy3Jaz/4c1z50/8OgMWpeQ584fMc/dMvQCzJS8n28Rz9Y5rQS/BzPlav0LXRxe02YEPAz6RA+TSrPrd+6hinj2mK+S5sM+H02TrlYoGKIzn9Z3dw7M/vohOFFFwHQ4CQARCB1c+aqTUJNqmTz0Gp5GBFhHJdJ9DhDuCvnxUJKm02CutmlJUIUTKCaA20zUJea7MbQLisnukwdbzD4GUv5co3vDEbuN3BdubwZUTOtsmrBv2DMSPbBbmuJoWyJhgxjL2wl+Er+kC019UrAZNCVOLQ7R1OP6m56sf+Az/5pTu57lc+QbU4wtT8Mh1tCE2EW3HZeOUuOuVenjzdYmnFBZu7aJ+ksagwxHMNfhAiVAomxtOdjRcZwYbrDbjKgDB4rod0VebzrXg2fyOAVDJzcolmK+WKK58PpTwWiFtNqksLWBnR3ecyUtGMbXHwBucYuWIMlfNQnkE4BmwnG96odRvg0Flq8fTpNfxCD3t/4EbKu3fzvN272fSSy7n7wx9nbmGWq17zSp53w7UURsc5evtd/Pn7fo5998ywYdcmnHwLa/V5MkWK9boDJlsLBmF96pQHoP1sAAS6R1oHhMRzPSwWYc0zLI19xgbo0LCwkBIj2bh7V+Z5gFajzsLiMvnAYfcVw5RzyxhvieEdAzgljZYdlG5BYkE46wK47lasolOPSBMJqSGJY8Bi0HRduosf+t1PkIYRXn/X+XmM7rmCol+mPVulsdSie0IidPqMsV6n3e0FoqEdB+vQc5EEuDLOSeGgjSU1Gp0aQGXs1IUG0ApazYS1qkV6PsFw/3kBSZOUOEzoy7v4xQ7BMHSPDeBXLDppAR7W+usTygogRmSBkjKSJDRoLQmxNDtN7Pq+SQyyFOCVAs79FAnzh48TrtZwC5q4VgOTu0BW7XmDjT03Rbuem5jcxdmgccBKBBYTa2yUZqVIYTKKShiwKRhL1DJ0WhLXLeJUKueHUkLhW41MQkqVhOFLK6huDSpCEeOaNBN544JVmVQZk6U8boWlOY/qUkLL5rB+PtM2BOlzcRkJnLj/IVxHUxzWWDrZs+y32GwBxmiEccGCMhovfY50OCUXCuMitUQnCiJA28zfSoORKYgUkNjIRRoPnUjSMD0/ZrFcptJTgUjjOA44KWKd58d66/lBBDJ+ZmeERoocT3xjmdtuPcuyqPCD77mZzXtfgjXpejIlnr0wAUQJUyeOk6gY7YMX5DPvdM5Y2/PFBjrtBJ26WKsQaGIdhs/FB1QRFq0FSSxIY4vVEqx6xhAqBVKh0xhXpsTtDtHyInLd1vj9fYy96nrO1jSnT8Wgu5DWA+NijcqqYueilfVymXB9pg/H3P2lJShv5qZPfpwX/exbcfIKLFlk+FyVv4LLdW9/C0m+xOwpQRoNgMhdtP02toSdlCgCYxQ4Lm4+V70IAKVzi7FSGGlpt2JarYS0lWKNh83Yt/OsrVSCQk7hC8nMwSeAGGENSLj6zW/D3bqbB+9f4sADi0h3FKnyWNECWceKc3FFllvIpmTqsWWqjRLXv/Pn2fF9N5LaJEumpAQrMEJeVEgwBna/7kZe9e9/jsWVPA/cPkXSlBm7fAEAcWRJY0m7pUEE6NTix3rxIgCsiKat0Qg82m1NHEGrHiGEixQykwJtwBhcV1IquPiO5MlHHkB36qQixqQxPVu384Zf/TX88iXc9sdzfPl/n+Hs8QDMIDLXg+PkkdLPbuVjWj5xzcH3HOqLKxDFOMLBRSKEIJEQCvEt5V+LUGCk4MU/9bNcdvUrmT5Q5+yTcyDUM2AJl/pqm047pV6PsEYRA20hpi/KBl/U5+ck5q3KSCnRjIx6+EVLcUhgZQJWZCAoie1owrOaubkOS9VVerZsZHTnXqxVYAS92zazZe+LqT4dceivpji0b5rp4y3itSK2nae96tBe9Wktuyycdnj6uKTTkUwePMLMvkOki0s4scEL8jg5H+d8oWRd/4VZT7RBJJaTX/sK1dMHGe2HoS29EBislIikSONoi5UzMDMt0VagidOW1b9xb7319LNDYcGUSfVZq5joxDA/n+L3GfqjAKUyUTw3i1wgqHRbegYTqrMt7vvUZ7jkypfhj26CSGO1oPeq3dz06d/hzMOP8sCffJ5TD32dU4em8VULR9nzQaXULsqW0dIlaYYcvO0vOHLXPRgvx4vfehOv+ZX3nnNmADSnzvDUPXdh0xiTpFSfPMnhB+8l77tIXQFdABFhpcZGmmjJ0FyDJDYolYKwZ4udwtRFcUC5e2y1vjB9CEdMhKlipWoZarpEy5L8hhzYaJ3fsghf4VYShje4zC8Z2gdP8Ge/9Mv80Ec/gtfbj9EQI3FLLuPXX834y15M+/QJJp/Yx/KZM8TNFtpaZODhuB6e7+PnA3oGBlmZnuaR//UZ2surHPzqHVz7tpsobJxAYCCMufvXPsrjf3k70ktxsahE4cuUoOAjfZfUahws0kK71iJsSeprGUkrpSDGHKosdK9eBMA7Hn88+fjIwH2RkK9LHYe1VUnYUKxMtcmPdIMMMynQBhE4FMcd+hYtIwM+U9MJJ+68iy9GLV7/X36V0vbLCM7vmoUc5HZt59Jd2//OOuQWNKe/cRdzi7M0n55h+r77uOTHRxHAkdu+wtE776THUaSESCI8TxK4ETt3dONVIlReYwARuixNrtFqBKwsxAgZYIRGCXvfO3g8eU5G6LW5fCd2nJukVD6hQy6XUixbSv0KpyCyOEAaLBopBaw5eE6J5XYHjMPiyUmeuv9hSCQDGyZwChJEjMWSAvG6T1cXxGri3AtjsPUVTnz1K+z7sy8j0hjXChZmFhnbvYvV0ye49Vc/hKmtUO4RbB7x2Nhr2TjmsmmrotBbo3eXR2FEILCEVY+lgxELp2H26RThumhp6zI0v/K1Rnv+ORskvghqZnz0DkeI77M6R7mScOmVOfovabLpqjKIKjgJVjuIhk+86DF5YJX6qs/Bg3XWagXaqSBOcmzcuptt11/BxIsvZ2TH5cjKMAT5jFqT61xxkpCsrjF/5CnO7H+Us/fdy8yhQ+gwplSSYCStMI8olDAiwksiArvKlVf0UCq3EU6EyEHshPRsKDO0p4DwawgTMPtoTO2xEk881ma5niADReyIux4+Nfv9F7bbXVSl/uTY4NtQ7u9pfGFsg4mdPlufZ9m8NyAY1CAbmeB0fGj61OZSZo5VSaI8p6c6TJ6KSMMKInEwIsS4gtLgMLmRIYKuLvKuh5QKrQ1rq1Xai0t05ucIWw0kEHge0knYeWmJxlrI02cshhQhLRjJxIRg206X3iGJqhhEHvI9OQq9QcYLSkO4AGcfDJk5nOPIoSZGOghH2E6a/uS7Z5c+87fWBVzd+ovI6T7qYC8JU8n8dMjQSJnpQytsKwwjiwakBl+Qhm0qI2UQXcycXGDzhM9gb46pk3Wa1QAduRhriecXac0vYACbajACKRVKSoRykY7EdxWel1ApaSbGCwwOWtI+h+4gZnY2QijoHSwyMBZQGOowvKcL66ZoJ8XkUrTXQCUuplFg8dAKrcUSx6erJK6Dg8Boc1TUO7f9nZWh25tx+4ZKtysFN2grSUKBJKFSkgiaFHvyWVKkshzB6pig5NHV241utAhUymBvgYHBAK8IuGmWE2hwDOQVBI7FxVBwBIViTHdviw1jLjs2l9gynqer1KLS1caVLbqKAaODZUZHuij3SIK+mA278ji5BIzBkGClRiqLtDlaT7VYPaE4cixheVVhlUJJsMZ86F0rq/f8vYqjMkk+a135046SuyLhMHmqTrlcxvVigmJIeXsBTQvhKUxqsHGIyrlsfN4GGosNlhdXSBqrjBbzbBqroLVL0pEkHYvRSZZWIMh5Pk7BIvwOUqUo1cTxDMUBh+7xbnSYsjLbobq2jJAePb299G4oofIdjFZgPYxrkEKibJHGtGbhFMzOK2YXajhOESEtaSwPdyyf/ba6xD4+MHATgf9/U6MUsSAfhOy5Kk/P2Apje0qUNhexOsFqg0lSSATSZJSa0YZ2IyRcNMRLEVEYYVODMWBMxjA7UqGEQrsuspijUHaodCu8koJiipb6HA9NFMc4SqGUwpqMDRbGxygF+RhfeYQzKZP7ElZmy+x7dAad+Jmnsq7WifqJX5g787lvC4A3gLpmdPwPXOH+mLYWq0KCUpXdV1YoD2i2XDWI2+WATDAmRKcJIjEoqxBCrWekDsJIdGqIOzFJGD0jZVLg+AFOkFsnh2KkioEEbSxCuBidMVLSUaRJghQSY7NESjsK5Ut816N9ps3S/hoLi13sO1CjuapwlI/CkMTOHz0yP/uWv6nR+m9skDgM9uWDxb92tf1+V6h+IyPiOKaxaijlCiSrCxRK5aw3UMUIqVFGY22SMT1SY2WKcVJwU1Te4JYlblllf0sgg+wzK9e/j8GQNT5Y5PlKlDXrVLe1GGNRSuH4Lq7r0Ziss7i/QWOhi6cO16itCpQoooQlJTqSdPRbPtHp1P5BPUJ3Vxv168qlk0j7gwrhCenSaWuiuqYnEMStGl4g8HoDhIwBnbXCotdvlREo6/xiJhbmgtsi0EjSjPZaryLK9V+JC8KlrIPWoqTE9fNIfOpTNZYPrNFc7mXfkxHVZYsj8gjrYoRtGRu97T0La/v/UV1id9brp67pKlRdR73aGKGM9Oi0BKvVFD/XTdhqI5OQoJLDBhaJRKRgjQGjkUJni7HnFiTXm+TO7bDISnrCItYXLaw4D4IUFoslUQLppXhBjrghmDq0yuJJzeJswIEDTRr1AKXBkw7C8ZLI8vPvnln8wnekT/DrtcZj11YqoYf7CixSC4d2y2VluYkQirgWkTRjCoUyKl8AV6w3d6WkQqOtxOBhhJeJt5DrhUy1XstT2PPdomThtrDZbUVWkfZ9VFqmdirm6YOrhHMVpk95HD1SIwoDpPTwpERLlXYQN7/77NQnvqOdonev1R56ea4SIey1SgilcBBCslpt0KgbRBwQriToUJDL5ZBFH1GwCDfrBbRkC89y+ozjs9ZiWVeN8+S1WX8tkCKHcMqIjk84FTG7v8rSaUttscip4ynTkwZrAqRwUFiEdJLYiF/6xbOTH/2u9Arf3Vp78NpSeSmv7MsdmfrGarCKdt2wtBLTaipou7SXQzprCQKF6+VxvQDHc3AdgaOyzk8hDFIZpAKhNI4E6WR0mxJ5pC0TrgmWTjWYfbJGOKlorhSYnDYcPb1GtW6RIkAKhZPpUKMTxu/6xbmzv/3db5cf6r9BuPZj0uESi4/VDqmN0SrB9RMGul02DJTIDxu8bk2lR9LVr/DyAhUopMy6Q4UU63bRYIwmbrfpdCLCBU26KgmbHlGnSH3NsLzYYXYuodkRCD/FVQZHewjroI1zBKPe9Z9mznz32+XPd5EOD2+UgfmQTIObfOGLWMRYmZ3/0XGMryQ9PQ7lkqVSsRQrllygyRcEUkkcRyERGKOIY0hNSqoNqdakoUOrIamuwPIitENJYpLMRAqJxVDEgNG2ifmcSf33v3du7p/uwMSFR2ZKA2M/Erj++xwpdmsZk2BIrcEYi0h9pDFI1SGXM/i5DADPd/A9HykEWI80dQjjmDiOieKEdidFa4m1AQIfKyTadsCarFRvwWp7SEr76yszc/88R2ae3Vo33FfQ8s0O9u04YmckIZQCQW6dvMzoEGNTsBkfKNcN4fnS43qQI4VECImQMusyxyKEQFmb5R1CHjXWfjr+Xjg0ddGxueJQvynI13Yc3hQpXigcVcloRIFYPy+VHZTKzhFkg2vOFe+yBoYsHpASlBUZGw01z/BXUZR8vt5p3X5z83vs2Ny3Xhbkb433XZ7gXScR1zjS7rFputGTvjJSZp7fZM5Oq+wEmdUaYwzKWmJhtNFMK+kcdIy43wu5Z2H5zIF/jKj/sx2dvQXc+ubBblrJREV4O0IjxownBg30YIWPI2gbHXnaVnNCLSitZ2o5dSzqpJNzCwurn+a7e3T2X69/6df/A1mxJXc+3VqcAAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAd9ElEQVR42u2bd5DlV3XnP+fe+wsvdg4z0z05aBCjDIigAAgsYQG2WAwGp3V5wezWmmRsC2PYLRvhBYq0FEUwNiatWRAq72KCDJIRkkAJIY00ozAzmtzd09PpxV+69+4f702QRthgwHjL/lW97tevf/XuPd/fid9zLvz79W/7kp/1Aq/hwmDVxOGhQfINQ66yzXk1tSj5RBIwbMREAeCMT73NF0NfzAXIYVOohy08pqfmll57D/n/jwCoD67efG7hWs8jLF1ivD7HZO21gWQ6NI7cAKHBKEF8gdMFudVkhSbPIUwCi4kPdkXfT26/E7r0pluPH73/i2D/VQPwwcnqWBZVrpai/ErEPCNUiwPlqKAUV6jVFGGtQ6niCSoxYTnGiML6AusK8lSRdYWs7ekuJnTTgGZLkyWQWLfig/IdVqu/WTl25CvvarXm/1UB8N5Vq0ZtmP66El6jKc4yCoaG6wxNZIyvDqiNV6mPl6lP1pCaQZdjVBwhIniv8A58WkAnhZUWrfl55mearBwXjs04luYLmsuK1Co85qGg0B8vsuQzvz8zc/znCsA7QJXXrXtFpLnW2+UdQblgZCJgzXTExHSNoW2jlNePURkdhHIIgQJfPH5p70FpQEFRgDgoUnxa0G3ktPfNsfDoLEf2dpnbm9E9rrCpgHU7ndfvmj187Av/Hdy/OAAfW7VxbUfy6/LIvarsWzI9YRndEjCxfQ3j526kum4EqRlwOd7mSKABC5KC9zhb9IT3GpEYJ4LSGkHAq97WlAAWlxYs7V2hcfdejt0/w8EZy/KMwSWx7+I+n3Yqb/2jpX0H/8UAuG5y8sqaxO9TYrdHIwmbtoas2lpm8ukbGNi6FqoaAgs2h7yDT1agu4L4BLJOb1nvwfe3IAoLuEBhlcKYIUxpGEwAokA0uAgSz8qeGY7e/SALu7s8usvTaJegCHdbKd705sOHv/7jyqJ/bLWfnv5dHcQfj7LumslVOVufFrDpikmmr3gKpfUjEKZQLFJ05mFhBr90FNtdwKctXN5CqRw82DTAJhHkDkUbRYbO21ibUOQFNluh6B7HJi2094j2EMbEayYY3jhEZQDKypC3Pd1md0wp89KrK9Wlrzabd//MNOC9a8f+ANF/pkUFW9YEbH5mnVXPX0V92wiIB5vhkgY2WSLtLhN3czBCHnpKqk42EzNzOOfgvgUO7jtO3jFEUjA+FjK5eYx12weoTmsK38FKB2VycIY8N0TlErq8CuJBiDS4mJW7F5j55l727WzwyP4VynmYh0H8tv94+PC7f+oa8K6pqbcEuriuYtrB1k0lNj+jzPQvbKe6fTVeWXy3hV+cJW3M420HrTKUtrjQIDLM3u91+fZnj/D3Nxxj756IrttE22xkOZvk4F64/7aDPHLvLEkjZvXUGHHZoUnR4hFbQN6mSBq4ooPCIqZEPDlJbVUJ111Gec3KSqK9jp77nGo1+WajeftPTQPeM7n6d6WkPuTdSrBja5Wtzxph6qpNBKND4DPozuJai6g0B5UDbbzOcCrCdYa4+YZ5bv3GEpXKBs574TXsuOqF1NZPoyohzgvJwhKHvvNNbv/Slzn64INsPU940a9sYWAMxBQESiFhCkGH3Cd4HaNLk+iBNRBGdA822f/VB9h71woPPdzB+JG8yKLfe8vRhz/6EwPwkbGpX8gDe72LssrajVW2nVdm8zVbCNaFqJUc5o+BPwbGgo16piAWRPDdMW787BG+e+MiUxc+m6v/5K1MXngJaOnd5wuwpuftFWTzc9zykY9w06c+zlAlpVIvUNpSH6ywdkPItvPrjKzTECekvsDEA5j6OqQ8THr4KEevf4Rd9+bs2edxWbXdIXvZ2w7v/8Y/2wT+fM3mqUjU5wJvV2+cNKw727P+mo2Utwzil49TLBzCu2VsoPGqhPJlVg4XHHko58BdjoduyvjuLccYP/dZvPoDH2X4nPN6wgrgpbe8SC+KO9DlKhufczlhWnDw0UNUhjbizCSzc/DgnYvcf8scx4/kDE+MMDQqkC9iU9ASYAZLxFEFWWmwvNKh0c3CaigXXlka/9uvNxcbP7YGvBz0s6fX/7VGvXow7vCUC2tMXTnB+CUTkCzgji9QSApaQW6Y2e2571sLPLp7jnYLcBUoShTVQf7zJz7B5KWXYZ1Haekt6vsL+dPen7iyLp2VZcI4xDtLt9Pk6H3f5+7//VUevvlG6kNtrvyVVex4psKZBCqgahsg2szxWx/mwLf2ct+dy3RbMR1X/txdhw785g+rI34oAO+cmnpVJfCfzpXV528N2HjpGOv/wwX4fD9+fg/SbUO1SpKMc9sNh7njG/NYmWDdxc/kKZddwui2LYAmjCpMPfU8CGLQghfweKSX8vTk972NSH837gkbEzyQQm558PqvcP11/w3dfoRrfmsj2y8zOFnCBoOoVU9B+yEOXn8nj900y0M7czoMWq/sb7z5wOHP/8gm8EerayOVoPRXUZ5PrBn3bNgB63/xbMygIl0+iM1nCEPBNtfydx8/yK1fXWDdBVdyzZ++h8tf/3rWXHQxQ2s3MbB2IwNrpnHG9PJ+AScef5qAvm8N0reMnjb4Hgze9+8rcJKDLjH+1B1MbVjHzpvvZuaBg2zZNkl5KALXJc8bUBmgNLiK9oEZshVH1halvWy/qlr9wteaze6PBMAvDw++tqTDX48k4awtsPrZQ9TPnyRrHIF0AaMsyo/w3S8t8Q83LnLWZVfy6g++n5HzzsOjesIiOKSnd33pfM/X0U90T4IgJ59yT3jB93yp79uHeBCNJ0CA4U3bMM5w/7duwyZtNp8/jjY5hW2SO0V5cpqilZDNt5ib66JsMJZ4mbmx1fzeGXX7GclOtTpakug1rigYHRPK04ah8zfiswVs+xCBSzFulJn74babDjG44zxe9t4/J5pe2xNGyUmhDBD0f6s+2nLydeKnnHx/Ii12onBK8FrhlMZJgBCd2qzAhb/yy5Q2bmLfw4ssHGqDLiFKoTvz0Jph4py1DK2vUx8NyFWKCdRr3rt16+g/CQCDgy8Bc5ajy+iqMgNnjREMBqQLc4TOo7zBt2N23XycdDHmil/9T9TWbsN79WMkn/JPuqOe9qiTnuuJfjKamGTr055Ge6Vg5pFFXJKjvKCswy0dIxjU1DbVmZiqgElRvjjLtFov/kcBeDloT/TKwiK1uqI6DqPbxyFdJCgStBdwIc25jMP7MwbXrGfbsy/pbd8/uT/1/vT3/keGyDiPcRAgvZThSe4bWzOF62rasx6xCuMELYLrNiCZZ2TrAAOjQrkqCJmI4ldf/gSzfxwAL1i9body+hlZbhkcjKhPxAQTMXmyhPauF0isYuHwMjNLGfHmSaqrRqDgjIr85IbF01xcokiSH6NAURQLLW545wdY2XsEEcWT6ZcPQrSP8K0Qm9ieq/EOIwWufYzy6oihyZix8Qoo8MIzLlu9escPBaCjeL7S1ANTMDDmiLcOoXwX322A7wUn7zzd+RQpIqKB1RDFnHLrPaflTsNDOit85dq38q3r3gtJrxI8WQk7wHn8yQ/77rCxwO0feh93f/h/cv3vv4GjP7jj8UbQX2Dh0DweQ2ItWZb1oPMWdI4vllCuSXn9MMMDBvEFWlSdQD3/dJnNSYIDgjb2UoOjVFJUBy31NYOQLBB4B06BFgSFFBrlgcUuJAnU4h4+eMR7nAgGBXmT73zgw+z9yt+xE0VjaZkXvO51DG7dCKYfElzP6+PAW6H50D5u/vB72PmV/8uqqMSxO7/HX//W73DupVew7unPZGD7NqYuOJd8do6ZO+9BR4q4mqLkhBMFpOgBkTSoT62iVhXKUchK4sjFX/qxCy/80GvvuSd/HACNicqQgh0WS7WqqdQ0lbKGooUowMlJO7ZYSpWA1v7HSI7PElcrFGKwQCweg6ex9xFu/sRfcO/nr6cexhiBh7/8ZfbfdhtnXfIc1l54EaXtm9h80QUoFN3GEl94+zuZ+4fv4eYOUw8jPELVxNhjDR78/Gf59uc+yyVveSNTF57L/ju/x9KjjzJUK1MtdTDanhZge2bk0w6Vmqc+HFEqFxxvFajQ7GgcPjwEHHscADaI1jvFtPIF5XJApRYgKscXXQQHYvDe4z2EgaEcFRw7fpS9t9/K2Zs29eO44uhDD3LLR/+C2VtvoztzmMGgjHIQuAJrMuzCYzz4pYN87zNf4Om//1/Y9LQL8AhhFCLNBfLjBxmMw55F9G1FawhKUNMx5zzz6QBMn3Mha7ZvZ3737RSUMNVBsCuc8sW+V6nqNlHZEkca8RaxMm0D1p8A4KQPqPrSttBrI67AhJZyFUQlIKf6EiKC0p7aUMjYYATkfPPTn6V75AAGIQbK5RqHb7+LYuYo1UBhcCjvQBxeF2AKJLLEFeGci85FoxDv0eUyF7/yJahYsBRYZfHiybXQNQrRmiiIiYbHAYg3THH5G95ArmL2788ouhGIeZwrdS7H5ctEFShVNSYQtDGmpMy2M5ygeL8W0SjliSsFUZwCC/2U9LTcLbQE4wmrRxUlrZnZuZvbv/DF3n0OBteu59m//VskHsQbLIIVcEohxCg3QGADynHI4Mgw0GeCUax5ygUwPEbmOnjpkuuCTAmF0mRakYvFuw7g8c4zfdmlDJ93EQceW2H2sSZI9ISMwSPkUPGEtRTROQFCuVBrzwCgEUTjXlnQBSIWvIU86X9dX3jnocgYHB+EOMB7x6YLLuCil/7SKQcErL/gXMJqGet8r/hRDi++D6RG+RN22i+H+vlBZWiU8fIQYgs8BUJG6BNCl+NcQGs55cAPHjwZZnUtZu35F9BpwtFHjuOz0yoqTm3J4fFYwGO8IkONnwGAwg0r0WgvGNE46/AnihF/YqP9z3TIkeMNEqW44r/+HgObtoOzJ+uYsTUTVEeGcP7J6XoRIUszVpaXe26oD8jy3CytPEUHNbJEQy4Y6YXWrqqw4bLnUlk9BXj6GTeV4VGsDSkWwCX+8fJ7wFqcc71H6MFKhguS4TPCYChJrCTq+U+lemWM9ydCc7+BAaI0K0vLzC40kdEpRjZt6Wm/KJyAwePLIbmCvCgItOlR23ikvzvnHJ1Ol/vvuIO1z3seonrJWWl8mF/7yHXQcey/dye3XX89y3v3UK7Xuebat3POS6+GagzW4ZVCEDqFBUqY1IDVTwAaxLm+hikQSLSQeRWfAYC2GgFywDuDzx3iPOieep5wA4Kmu9DGpx5TjwmiUu//ok4GoJn5RZZHJ6ioGp25BaSxQino7W8l9Qxu3sQLrrmajc99Lg5L++hhlg/OsPbii4kvuBgwjD7nMjZedRV/9Sfv4IUvfjE7XvnyniDO9yUTsJ7W4RmCsERmOzhfnFneKlAFONEUgPIaQ3BmIiQ2SJQonBfSVJN3PBQKCfokhoDDYooI11aoHMJ2gcvy3iL00lBQTEyt5/Wf+EuMN7T3HuK+G77E9//Pl+k2mkxfegXX/Om1jGzdAHhso8nX/se7efiW7/Dyd7ydrVe8CF0OQMHw5k287uMfJSqVTtm2SN+5CfmxBRbvvR8JPVKzOPIT6nrq1kKwHUvhFAWesvO47FRefhIAp9yi8oI4TZo4bCF4Z3A+OBmqpG8KSglBKCzPL7E8e5TKlvV94XsuJ4rLROUqHqhMDPPCZ53N+PlncdsXvsyr3/9nlFePgy0oml0+d+1beezvbqAGXP+Hf8zvfHqKyWdcfDKUl6uVU7TRCX/Ux+LIHd9lec8jxPWEUk1Q6gn8mhd86um2LUlXYZ1BogC8WzzDCeYSHkv7zE2nY0najqLjECLkiZW8EQarAXmnw84bvwrkWGcfX875Eyl7r1A47+Uv47f/4iOUx0fBFngEU6tw1jOfRlGKWKIg04p41dgZ33NG/SoCCwt8+68/RZC0WDMIg2MhJjLg+vxJv+1WJAVZCu1WgbcBNvVEqT12hgZYnR9UXqN9QJpY0tTTaqYMTtR6nsHaHvBKEZcjRoYdcdXy/a9/naf/2iuob3sKPK4k9mh3iv11ShOPxb2iygPOYkV4xiteTjQcY9MOXlUoDU+cRpn5Xo7gn1C3OceNn/ok+++6g9VlxYaxkPKIIJHmpL3iQRm6HUueQqdt0aqEFUWhzcEzAOhI+nDNm8JIZBrNDkk3IJm3yLoElO09eS8QOILhnIGxgsEwZ+HQAn//9nfzsve/G7d6VQ99d0pTPf1CUnmcF7T0vLGI9CivKOa8q19xZi19ki+zIEG/oQrJgUPc+qm/5OZPf4ox5RgejyivyYgnVG9hZ07RaHlIeqRNdwXyJEApR6GSIg39w2cAgLBfFxxS2m3oFp65uZTyjDCegQ7dKTMQRzyoKI04Nm6okO7ssP/mm/jiW67lqj/5bwxuXd+j+0/nf/oRpJeQnAKmNyDx+NzF+17dpQDpdNj37VvQWihSy8EHHuSBr36NlT17GNWWuNRhets4pVVCqVrgXYacJOAULlGkcznNJUi7HqMd3qWHokT2nwHA6qGppXT26E603VDokIUly5qmIZ0Xymti8Hnfx3mCMKA0phmZhtH5jHw5Ye8tN/LJXzvIxb/4QkbP3U5hHJI5WkeP0Wgsc9lrfoNgfLwvvnoCJfpEZswj3vHtT36av3/3+ymXDJ1uk8A7dO6pBDFx1GH7ORXi0QajUxWML/CuQDQ9LfCatGlptzTNRs8UtfIUXu2sz61ZgrnHA/Dae+7JPzI5eUtu5CWFDmmuQNbSzO9dYd34KOji1FNSjvH1g7Rn5zjr7Dpu9wrFfIdiZj+3f+xjuFCRBVCkCWHqyZSQ5Ytc9ba3IMHIyWzwybjBvsdg799+lVs/9DGGLOikizYJgTjC0LJqJGTT5lGCoVnq6wJqE3nf7ou+yYR4YmYOHaXZCFiYdygV48jxcMtruSd/Ulr8pbre7YbyKoxEdA2lOKdUtdTHA0ylb4/K4ZxFiRAYTWe5wcjwKOIUedrFSopSlsBZRGeUQkc90Oy8504q9UGmL3p2b0Kkn6jLaa0h368OFnft4vrfewvh8hKlAc/wsGVoIGV6teGs9SGb1kBYWWBgozC5rdqTwloIXb8gDOguFMw+0GB+j2b2KBAYCuUayhVv/8ZKZ/ZJAYjT5vzaevXyWOwm5xTdTpexyQEwbQbGY9BtvO7ixGGLnGqtSlAOaHeOMzoUMDVWoRoWDEUBY9UyI7WUqYmIrNvBpZ6H732U6Y1nM7xlAxbXy+n74cqLw6MoFhp88Q/fzOwDd1EpZ5y1xbB9u2JytWFgsCAodaiMaYa316hvKKECjfXgRaPCCFEORNN8YIVsb519Dym6GZhIYzW33L5v9n27TguujwNgF/gX16NAiX6JiJFO2iKMoFwV6kMxpqz6/IDqzTN5Rblao1KvkHWXMb7JwIBibLzEyETA6KqCgRFPrTbI0qInbebsvvsBtjzrIuoT4z2OQASRfjPEwa3v/jA/uOF66rGwdkPI2k0p8UATM+yoThpGNtYZ2VTD1D1Ocny/StVhiNIhSERnNmd2V8KRPXB01oE2WGd9kebvfH+z8/1/tDP00srAoUKpF2tkzIvQbnYYqMUoEgYmhhAKlA4QHWK9xxcFcUkzMFEhGjP4QYutd1EjCfFQl7CkCVVAoBWLxxp0Vzoc2LWbsy95FmF9ABHd7xVqdv/NF/nWBz5InYTRiZQtZ0fUJlLWnzPG8JoBqmMRYb3ASQcvOa4/aqQDgw4CcBrfLXPoByvMH455eE+HtAjRSlMUxUO20b32xizr/KMAfKXV6ryoPhhozZUoQ5EIWnsqFVC+RWW4BN5hQ0PuLJ4CSHE6x1QNtbEKgxMlhiZjBsbr1IdHydtdTJ7ixLGSaRoH51k+dIztl1+OxCGC4thdd3PDH7wV1ZhnuN5h+44KldEG6586jilpRDyeHO/SvrPrVWiCEAQBYgKwhoVHGizuUzz0SMbMEogO0IB3ct2bFhZv+pF6gy+qVh/1Wq7W6DEnAStLKfVqHfEZUSzEkzWsz3okh7Mnm5jOOXyR98gUV/QT54LK8ACtdoOwEpC1PMlim6OPHMDZgg0XnUf70Yf44tvfRmPvbmrlgqeeXaI+3GT11gHiUY0zJ4YuTuS5oG0A3uBDMHEAusTK/pyjD2YsHinx2N4OSEykQgqrd2nr3vgjN0e/1mx2Lw+DZWfCX/IqUD4vsbzQZWCgCq5JFApxLcRog3jBuj5tjvQyvBPhTfJeFqkNpeEareYyQyagvdwmSz0H7tvJvm9/i9s++xmO73mMalSwZXOJ1dM5E5srDKwdpjAphUl70Udcr7ssAt4ggUFXPcoEdA+2OfSDjIWjAzyyq0GRGAKlcc7Y3Oo3venIgTt/rAmRwXZ316rB4S0R4Tk4R16kLK7MMzpaJWkmDA7WMKUKul8mO1f0Wmcnqa5+uovCW0egFeWyodGep1qps7TQxeae5uw8rpUTOM/0dIkNWxW1NTkTm0dxkuCNxSt32rf2HLg1Hl3xGGNIHmux+P1Fjs3EPLhzkbQboMSgxZPk/K+7juz7s11P3l374QDsAv/86sidgU+uUl7GMDl5nrKyCNVShWxpllq9hq6XUZLhcIjlcVyf9DWilwQXRCWIyopGo8tAeRhJO+i8Sy2wrJ0W1m8x1EYLpncM40sJXp8mvD9F8ygRdKQxJqS1t8Hxe5oszNTYvbtLqxWiKPdSA5/tzjr+Nz/Uba78s2aEvtlcbLxQl/cowy8rUaGokHY7J2taRkpCt7lEXAsIB0NMqPDO4/pV4wnheyHOAgUeS6lcxagKWavNmvEy06s9G6YNQyOasJ6w7vwJ9GCXTCV45U+mzScSJvGesFRGSUxjzzILP1hhaXaIe3cVNFYCtCqjfIAX3y5c8ttvmZu99yeaE/xG0tr7gnp5MZL8F0TQNgzodByLxz3l8hhpu43yOXEtwFfBBArB48RhnEO5XudYOYXyBryhUi0TlC0Zi6TSQuop9VWG6e0jhPUMyFAelAftXa+DJgVKZ4RRlbwRc/i+RRb2OeZnyuzalbK4FPWbKBoRnReFvPGNRw5/4acyKPmNZuvu59VLSYB+LlpUYUKSTonjxzoImryZkbW6RFFIVC2jQkGZHt/fI3MMjgh81PtbFZSHYgYna1THywxPDTOwqoKKM7wkOOV7EYaew/PKYyINWZnlfY75B1o0j9Y5+Khm1+4VWi2DkhAJNYVIkYn88ZsP7f3QT3VS9MZG9/ZLolIqRl2ulNaGEFt4lhZatJrg05B8pcB3IDYBuhwikSAGHLo38aE8XnucsliXUpChI1Chw5sCjMJrhdce60FLjArq+DQgPdxl5r4lFvdpludqPLIr4+D+ojeN5jUiDq9MnhXqbX948LH3/EyGpb/Z6dx2aaU8Hyl/mZE86vUBQrptYfF4l6ThcA1IjicUTYcixIQlVBCjQ402DhU4JLB445DII1HeewWCBAEmiHp2XJRIloSFg11mdy/R3VvQOl7hsQMFD+1ZYWnFI4S9ZocIeNXs5MWbrj166IM/83H5D64bulKcfl+M3p5gej0BuhS+S7nsmRqvMDlUIp6AyriiNCDURw1hpUCXei08UapPubv++QFF1oHWcof0eE6x5Ok2DVlSpb1imZ1dYm7G0umGiBG0AuU0QoC3ejdWv+n1swd+7HH5n+DAxKq1gQ+vaxrzKhukkquMXIUo6wmsI7SWgRqMjAbUB4W4khKXC+KKQxshDII+9xHgbERRWPIkI8sLWpmjm2iay4a5GUu76bF4RAWIaBBPjGCt94m1nw9d+a1vmPkXPDBx6sjMO9Tg1GdegUquVYodhTJ4B9rRG1jKQ5zN0UGKiQpKZUtUygkjQzmKEFGIj8nzmDTNsEVON03o5gVp5rCFRkkJh8KLQ8T3iDkRcstO5/27mocP/3yOzDzx0JQy9tcDH73GiDrLOocVhfNBLx1SFqTA+wLns16b3fdyBNDgdb+77BGlkP4wtfeuV1cAxoUopUDph6y1H0+K4ud/aOqJ1ycnJ8dyZa7OnHulNeoZXqsBlPQGK06ckvG+/+TpjbXIaQOSFhCHqAIRh/Y90hQnKxHhHXma/k0h8pXXz87+6zo2d8b0FqgPrV59bke554k2l4g257giWVsygQaN7psJIhSaXoh0rj9l70lIrPbqoFh/v0Z9J3Tc9LqjR++Tn0DVf45HZwm2bNw4lKftDQNKttlCTznvJ0TpYUQiG2oSn6fGslhG5sRx+HjgHnbd4rGZubmlj/OzPTr779e/9ev/AeRGMf/ex8vAAAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAf/klEQVR42u2beZSlV1nuf3vvbzxTnVOn5q7q6q4e00knhMQEAiEMEmAZosgCAoj3Kl5EF7ruihAZjV6ZRC+DV7wC18XglUniCiEBOtCJARISOnQn3el5rO6usWs643e+Ye99/ziVsSOCiniX7lpn1T9nnW/v53un/TzvC/+5/mMv8dN+wCfAnR4crBQc1hcQWxT+6IqNByNX9HpW+o4WOIbY0dmScs2co+1Za+VhTfPkQ3Ot5U9C+v8dADeDHBy54JJW3H5hLnSvToW5OBXR2pxsKM8KtALrKSQCx1hcI7FWEWmB0QrRsToW8nTH8fcqY74rstZdDyws7P070P+uAXhfYag/X3au861/g7Hiykw1enw/JsgH+EVDuTeiEHo4oYfyXQQChQAtSDNF0rLEkaa93KHWtNRbgjSRWOHU2tp5wBj9RWni2981O3vu3xUAfzY83GelfoO18k2eSLcWfEtPxSM/nNIz5FAeLFEeKlDsz6PKPiKXQ3nu6g4k1ghsnGKaMaLRpLmwzNK5NufmMhbmDCuzGe0lS7udYVGHnEx+0gjxN2+dmVn4mQJwM8jc6PhrAod3KNPYHoZQGLT0jUlGNhWpbhqkMNpP2N8L+QAcAToBC2C7/wAhFAgB2nR3ZDNspmkttGgcm2b+8DQrk5qlSU1tWpO2DB3h7IuE84H22Zkv/RGYf3MAPlqZWEuYvr8j09f1qEisHYa+zQHVbX2Utw/Rs76EExRBOIAFYYAMbAwYrF7ds1UIAqwEoRQAxlgEAiEF6BTTMaycjKjvOszKoUXOTGecnVJEnbyVQnw+Nrl3vn3mwOl/MwA+NDT00pIqfNhmnQv8aoeJzYqh7T30XbGe3o39iEKGkRHC5iDWmGgFGdcRpoNJIoQQCGO7wCCxKIwUWE+hpUKqIiooI10PpANWgA4h0dSPTHFu1yHOHYw5uk/TjnN0pHMw6UQ33jQ7+82fOgB/MjL2Zs/xP5TLWsW+kYz1l3oM/lwvA1duxinnQMRY08CkLUQrg2YNk9ZQGLACIzRK5rBGgpOiTYYwLgiJEQYtJNY4SOWB9JC+hxt64BdAhuAUsCsRi7tOMHP/Esf2xZw52yK1suFI56b/fmb+r36S86if6M2PDt6UU/ypa5NwdJ1gw7NKTFy3merlY6i8hLiJiWukrUWi+iKqUcdJ2kg0QroIN490QogL6LaH8gOEK7BGIqyDROKqFFckKJ1AGkPSwqQNbNJECgvCInyf3Pgawkoep7mCSTJqzZYfpN5Lri/2xrc36/f+KwMg+JN1E28TpvP+0Gm6Gzfl2HhlnvHrtlPYNoIlJmusoFfOkbSW0HEdaWJcmyGFAreP9rkSkwcl+x9Y5tDdc+z51mkOPLSItHkGhysIB0RUYvGsIa7nCb0S0tcolSGNhSwlbbWwcYq0IJSDP1ylZzjExDV86dOsa6Wl/4Lnlyudb62s3PevBsBfjU+8WZD8mRYtd2JziYmrexl/6Tjhmh5I29j6NLY2i0xjFAkuMS4xwmqs7GXXXSvc+pkzfP+bNU4cMqy01pCpTUxPSQ7unqXaUyBQHrd+9gT33LrCvu80mTy4iMqgXC2jHImUEWI1eJqoA2mEzIMzGFIeqyKiZeJ2xvxSR0rC578wGDj37ebig//iGPCR4dGXeFLfYkQnP7ShyMYri2y6fgP5dSF0UszUFDKdBZVgCREiAZnRzUwhD/9Dylc+Pcfgmufy7OtfQd8zt1MYGaPS18fcwUf4xO/8BuO5GrlcysEjAc954S+T6BZ799xLuzbJps2KK148wNZneSDaaKkwNgBhoZDD6VmDCMvEZ89x5u+OsndXm+OnJCort1JhXvn2s4d3/LMt4IO9G0cDof7WE+nI6KBl6+U+4y8fpzjRA7Vl7PIRiOsI12IcAW6AsDla85ZOI0BFFe776lnOzRX4rx/5Sza94QbKE+vJ9VcRQYjtJHz/tq/gN5qsTDtsuPRarv+Lj7P51b/Ethe/EC9X5vD3T7Dv3mm8wGN0Swkr2hgpUTZBpU1sZhBugFPuI1cIkbUF2q2MejvzhIkvu6pY+uo9jUb9JwbgVaAmesofl0q8MAibbHpGmdEXjVF+5gBEC1A7hUgbIAVCWqwfUF8eYMcnZtn5f89x/z8scuZwhK5VqNcdhi64gGBgiLn79nHytm/wyBe/xL2f+hTpzBQ5FUDmk/kuY8+6lPzYELn+ATZc81y2POcajn//MAd/cJyJjTnKgxJDgiRDYjFaoI1AuR7OYBVBglhusjLXgo7X77v5wVJt6asHeKzu+vEAeP3o+GtdJ3tPrGK5eYvL+FV9DL5gC8IuYZdOQydCCBdrNcL1aJ7t4csfOcLDD8ZsvvpVqPXbOLxrEtUUGGs5tHsPe+74Ovd/8QscvufbzOzbhVmZJhAdRoaqmKzDzMI0u+++k/ldD1F2PYpDfeTH1zN538PMP3Kc0VEY3tyPkhrhKNAaYS02jTFpC4ouhcE+0oUasmZZWTB0UBf2VMOj9yw39/3YALx9ZKSad7xPe2k8uGbIsPEZgvGXXYCquMQLJ8niOZRUCAwol8a5IW79xCTHDhpe+Ju/wy9+6E+49Lpf4sw99xPNHMb3UlRk8DsRRWnxZIrvp+RyhqFBwbZtvcRpnfrKCl5qWTr0MLt23MbCoUOc+d59HLrnPopWoYRhaTplaUFSLAV4RY0wKVKnkDXRugbFKrmeNbQm50lqlnZLS0e4Fzw/l//SzkYjeupZnacDoN8Vbwik2CYcxYZRh6FL+3HH8nSWpqDTQEm6ZS0Cm/Rzz5enePjhlBe8/td48e/dBGFAa89DdBbP4YaabdtGmTzVorbSwsEhcARBvkgu5+H6MSdOnsXYkLwfolOD4zkImXBsxw5IBE4hR5z67Nvbov1QGynabL045BffOEF+qA22g7QddHOJRMwRrtnOwDMGqM9Ocm45wkuL2yKh3gB89J+0gD8rFPr8oOcvtM76BwYc1j6jwPC1m0llg6w2T2AjHAvgIrKAk99rcs9Xp9hw1bX88gc+iKr00jhwmFtufAu1kyfJhRlr1lY4OjvPbGrQbo6WkdQSy0JLM72sObskmW9I2jYkMhLHBvjG4CvwHIuUbTrkGLr0Mm74wPsph/3s2XmQuBaz6RnDCJVhVYqWPrZjUALyfVU6s+dYXIyI6gaUGn/RYP5Ldy422z/aAsql65Urt8ZWMzoqKW4q4ZQd2nPTuLqzmjclwkpsRzBz4hxpR3PJVVfj9A3SOXWM2266ifmHDxHmU8ZHy8zPLtFsO1x/49sZvuQKbKoxWiOc7uOt0d0bIRCvLHP3+95PKU6Y2NxPJ6kRxw4P7o/Z/IKfZ82Lf4Hhy5/Nkckpfnjfl9myvcimFyhSRwEW16SY2gLOyBClTQMMHk+pn2thM7baNi8HPv2PAvBlUDNOeIPWqShVMnqGFZWNeYhmCNMGSliEXb3FSUnchqil8P0Ce7/+TUSuwsG7dnLmhz8kKAqGBiSb11XZc2AenAqbnvUCBq64/EcXHq023/vLj2OnTlDpi3FCmDqd4rspP9xxB5e+9nryQ2t50W++mU8/eA+77jrNxCXjuEMe2DZCJtg0gtYClc19FHfNkgsNtUYmpPJe+yr43BOZJfnEZ6+M9G8XWl6Z6JhqKSEYCvBHHHRzGtd2kDbtFjhCgnBQlPBVFaUCZg7tZ8d73s3UPbvBSkYqDpdu7QXqpIlBpx6dTrZ6BQaMPf9jodmOiNMUY2P8fJu+cUlY1hRzbRr7dnHvpz8LwMTVV7PxeS/lzGTM2d3LiI5AGAM2QxBjW/MEAyF9a4pU+wugLAJx5TUjI9ufeOYnAZAY90XK6pKvOgz2C8L1RaRuQ9R+QtFoQQhMVGH/3ZajezRpS+MqCHwHVywz2pdw8eYCaniRYMQgZYqrNMaspmJrVlF4/GOFBQE2TrCZwZIhiyk9mwPCSoPBQUkgM/Z+6Ws0jxwBX3Lp868iMj4njjTRbQNadgtQkUG6grTLeOMlCr0KKS2BcEqY7EVPC8AnLsPViOcpm5ELIN+jKK4pQdxCCdFlbFYpLLIS9986wx1fOU6rPE5x+3YaWNyiZuNFARc/08fvXWT40j7CwTxCZNg0wibJ4yA+5fBGdMHRSYrWKRZLJiyqpOhf47NpvId83pItnmPHBz/C8a/dxt6vf5ucCUlTQaoFSBdsNxYI24G4RmmsQr7sEAQeVhsyIZ/3JnDPA2B6ebBiFNszMrxAEuRd8jkHmzRAqsc3LkMWzwp2f69BbmQTv/Kpj/Abn/1rRrZtQ9s6gxMC2b/AwGUlgqESxhqUklhj0EnnUQ7sCZ8nhwCtNWnaxnEcFAHCCAbX91PsidiyvkQoYw5/406+9MYbWfjuQ5Slh+s4JEmymtTk48+IWxRLUOr18T1FkqUg5fbhfL5yHgCuZZ1VYkwLTb7gkit6CJUg6IC1j7uACZg53WFxMaNyyVYq27bhVvoJir102jHWabHpOWvJbyyBSghyAb7vAoIkSR+3IiGfBIRY/X2NJdVtAj+gVBoEz8PpE+Q2SvoHBL15TYmMPuXjaYF1FIW+Mq7nP/mKJwTYBEQTPzSEwSrviBgLC4V15wFQTJwtykrHWsjnXQolH7F6q7PCYld/1KSS+lQDk7YJRwdAhWSNmMXTMzgiwJESv1LGJjmm9zc4tPsstUZCnCaYuP20gd8Axq66QCeGzNBqao4fXOTU7hqdOhS3DeD3pWy7aJTqQJkmCY2c4JzJOH58HpXlwDy5rLEmxWY1ghByRQchQHmu44Viy3lpMEjt2ijwiJ0MZIaUKegmdtWnHg1+oqNxFlO8NKBamuhuenEW3VqkkJPk/BAThdz3d6f43s5TxKkgFXlqVpBFjfNu4wZBhn0sxGRxStbJMduMmN4xj7m9zdrtRV7xlgsYvsSwMFdnebHJ4EXbecYbf52DO3YyueOz7Pv2Ape9sg+clS6HaC0Ci7Ipvm8JcjFSpUiREZrO2vMAaHlqAKlBahzXQSoJWYa1AoShG6MEOmpjUoOWAn8V8LTdIItTvDCkXKgy+cMZ7r3zJCOXv4Rn/PIrSHDoJJKxZ175tBbwmBkaQ+/oGn7hD27GQeN4lnO7H+KBz/0fvv/3J7n21WtJxSL1ZIUrr38ZF95wA8MjE3zmG7dy5qFltr+4glcV3ZT6KKLWdsEQFiuBzKNhigOw8mQAUqV7A+sijcT3PKQQYEyXroYuAbH6xtIsJURy4hvfZMOWCY5/awdOvYNbBBzLyskG2ByFoXEufs3rIch1jxmvZkD55MMLBBqLwZKv9vJzv/rqx77z4LkWeXqJpmNWTi5Rb3XIXPArvavBy8UEIZHu0FhpUa0+5dZrLdaabkiwlsxajJC951eCIgmkdcCA0YZMZ1j7lEpZSqyS+H5IT8Flaf8jfOa3fwsnNeRNRqFHE9k5RJbhuYJ9d9xJ78ZP8Py3/g4Y0aW4BdgnhP5VnhMhV9GwFm0ylHQ5/s2dfOPjn6BXpuQV6HqBuF0nczWFnioAywtTZEkLRzlkafbU0gas7gIgFXY16UhLcJ71CatWw6clSw1ZJ0MY0303Qq+GKg2OxR92yPWlQAuPFNfNkK6mtxzguZpCYClVFGVruO8vP8mxW28DKYEE8aTjPxpeLBJB19wEynFZ2r2Xr/zhe5DteUwQUSmk2KhNp5Pi5XuorhkG4NzMaTLTouC5OPLpST+jDVrLbkq2Gk8/jftJE3SklWAFOpVk7bRLOAjT3bTQoFOcnIM7lLDtQo+hwQJJoqmZjIVMc/zoCkIMUCx7XLCtBxG0CZKYv7/5A5y9935wvW4VjH3sD2HBCoQBaQEpiKbnuOWd7yadPIoftNm8uZf+qo9UEVG71fXxLIU44/iuh7DKJywK/EeD0mNFW9eN4ygh6QiMtiiZkZpO52lKYbNksWQGskSgU7BGdaUrI7opxrpIaVm7rkK5YIiSBm7/EC+/+YM87003cnahwP33LpJbU6WnXGPLthDrRiTzZ7jlXb/P8omTXQHkCVWgEY/uQgMZtl3jjvf+AbMP30/Bh62jedYN1ykNS3A8lHXRrZS/fdfNfP6Nb2TmO9+jR4W4+QjppU/mea1AJxBHmjQRWOsiHBc35y6dB4DCm+9ISWYNzVZCHBmyjgXrY7UC7YH2ECaj0O+jSy4rrYihyy7nst94I9f83u+x5pKrOPDDBVaWLcMTRYaGEjZsCsnlOjSPHOLr73k/6WINB/m4MLrqmFZaEDHf+thH2f+1WwhsxNiQYMNETDDcpPeiIs0kwXdDAutTO3ySybt34kdLlPOaUtXFCZzz8kuWSrJE0o4M1gYkqcSNxPx5AGRKn5bWIIVL1NYkCbRqHcBBCNmtsa0DUmN1k9ZSB8cGLB89TWdqGkohV//qDfhZjj3/MElxqI/SRJ51Y5JtQwVKKE58+26+/scfRnSyJ8R/VoOTYM/nvsB9n/w0ofKorlFs2gS5apuBSzZx6CHL126Z5eSxBFKFkgbX1+SKCVsu7iFfCPD8sJv2xKoYKyXNlYiopWnVY7AOGRArc/o8Ruiagh+4gl9zhSuxGX3DLoV8V+5GZd2tSkAabGxZPNxhelawNFcn7AsZu2I7vRNbmTu9wL4H7qe/ZNh4+TiN+iyeU6BVM9i2Zmr/AaTvsu6KyzFSYkR3E2fvvouvveedOJ2USi7mkovzhNVlJi6b4NRxza2fO0mWu5Cr3/QWtANLZ46zdWPI5gsETrFJ/+aA/JDi0Y4a4xiEdmgc0CxNCk5PSjIjMSLOOpgP3VVvTT3JAvyUU8KYMwhNK9HML2Y0ZhN0rFaLIAMiXZW5JYWyy/CIwlMdvvuZz1E/sA+Ry/HsX3kdqVvi9L4lRNRg3TOHCAYytl7SR2+vpuQ22fnxj3DgK3+Ps/oGlvYf4Na3/SFytkbBb3DJhQ6lSsaaiy/gzBzcdcsJtBrh1X/0xzz37Tdy3Vt/C+F6iDSlWIkY3RzSt8YDkzwh+CtMxyGdM7SXBUlsUcogJWf8NH/qPBcozY0uZ9h9mdQkKJYWJUndI1kSQPhkz/IkQVUx3K8p5TK82WXueu/HmP3OtznwjdvwMkuqq0yfEHSaFdZt2ERlQLPhQh8nbJOLa9zxwfex9MAusvlZvvqOt5GcOYnjOFw0UaFSjRiYKNCIcnz5b48x1+zlune9nXUv/3kwCUfu/S6inZBlguE1/fRPFBFuuprk6eb9LEe05NJowPKyxlqLEhZj7b7SXGX5PBe4nRlzbaWwxnrOtZlQJG3LaNVHBh1Ka/Ig4m6EtatVi5VkKykm8lk+lzB/fJp9O77J9J49eNrSjiyPPLTArntOUF/skPclpZxD3gtZnF+gVatzZs8+znzrbuZ3P4D026zb0sP4eIHq5oDqWIWdtx3l1LEeXvPO93HRr78elMvRr9/JHf/jDwmzFcpVy9oNPmG/xZJgfRfr6NUqtpeZ/XVWTmhOHc9IjQfSYET2qd+tHf/e03KCDv7O2Ji6I2UpiySzMzH5EeisxARV2a1jJRip8Qc8yqN5RpZTZudSkkY3OFoLvtdDJ3EYvvhFlIeqPHjXLezbc4z1A0XWDg6xcdM6Dh2dJjp+jDPxEdyCIKwE5MKU3cdOMygDxpYVzTOCclhl7RU/B9Ll8M67+cI73k3YbuDnI0bGcii/m0WM7DZZCKmROMSLHZozKQvLECfdu00idN1Jop3/KC1eqtXOjZYKzw91tkEYRWo0Pb0hJqhTGcmBTdEupFJiU00QBDSXlxnqCSioDjmZUi330O4YwuoaXvfZz7H1ta9kw7OuItaCU6cXODvdoiffQylXYCVKiT2XWtphpZ0yOdui1Q6ZPpRw6pE6Nuuh0Uqpn97Pwt493PUX/5tsdpKeMOWirWUGRjtUN7vIQoJ1FMLLQHSQ+Mzvb9A4leehowlJAq4rSZX4zv2nlz78RJnsSQAcAHtdMecquF4KV7SiJl4gyIUZxd4AtzcPJkYhEJnGc1wc5dNpNyn3+pR7Q3r7h1ha7NBoGoaefTmVTespjY2x7aUv5+KrX8zcieOcOrKPobERpusNYr/IlmddzZqrrmbbK1/Fz//2b7P5iudycNcB9EqKEoKZmVNM/mAvfuziErNpi8/QuGFgIqAw5pOpBMf1UAik8GhMa+b2dpg+LZicjnGki9TGZkn6vo822rt/pDDyirw4k4rg5UrQb4BWs02lVCI1HSqjfSgRI7IUKSVoTZALKVTyWD/GODFGS2Yml2kvJOy/67s0Tp6mUqqQ6xvCHx2gdfIYR+6/B+VIFuotXv77v8+1N9/MBS97Cesuu5Li6HrKvUUeuH0HQatJtUcQdRrkjSDvtdl4QZ7htZLCcMLwRb1kMkY6AuV06xTdDph6qEljqsAjB5ZJMxdXKMjMIVNvv+POJPnRwshvzjQX/tdYzyeFsB9xlE/ShjOnEoKyx8LDUwxe6IOjQRgyBcbROFWPvp6AQd3L1AHNyEgPnYWItLHC7s9/jt23f5ULnnM1lfG1HPjm7eRQ2HqbIAVhDJlJ0CtN0tMzTB06wr677mDx1FHW5+GZl45RW7aotE1QCHF6LX6fYc1FVRK/QQaErtdN09ajfmSFeMph8mRM1PZQwunyI8J+8q3N5sKPpQ2i7d9oJf+bUGobbp6p6TalsiL0UvI9lsJEDkQCrkFbg9YxuOC7mrBsqA6mqM2Kk2cbpJEkbaQc2fFVNBYhJRVPUfJcVoj51sf+ir137KRTbxAtLBDX68isTZ+TkC9meLkFqv4KmdPBqCal4V4GJyoov0OUSWwgMFKgyFE7lbFwTDE/5TI928BRIUJYUiMOJNb5mx9bHf5GoxFdm8+vWOn+kpVKkgW0Ggnl3jxpZ4Uw9PHKeaRykSi0tWgk1igCxyduL5PPacb6R/Ad0KaBlSlSaUI/YWJtnpHhEjMzy9iGIDo9h11chKiOZ2JyNqXaY9hwYYnyuKGy0UP1BwxuKNM3GiC9qEv/ex5OYHGFIjoTM/WwZmGmwoFHVtCJi5AWbYXW2rnx7VNnf/AT9QcUm80D44XyJh/3YqMz4rRNo7lIb2+RqN6hEHq4+RJSSaS0XX3PWFxHUaoUQWnSuE2xJOkbdOjr9RjoDdg00cPgkMYPYkr5IkkUIZwYP4wpVqC36jAxmmf9hjyqt0llS47S2gKlUh7fV2jbAhmjAwMheFIRnW4y8+Ai9YUi+/ct0qpZHOUhMSTafGHX1NR7f+IGiQNgrynlf2BN+jIH0S+clDjp0KxJSrk8SW2BfD6PUwqRToYUBmkNxiYo31DoC8hXcxhl0GjCUFDsSfELHXL9FreUobwmI8MOIwOWsTEYXysYGdHkyyluucPAphyFEUEmmihtgBhj20gnRYUOSvrUT9SY+WGT9mKVwwdbLC6AowooYdEiPZjY9L/8eSOq/bN6hL7daNSvLuSPKWVf4SA9IX3arZSkaRkoOrTry/g5iVfxka7udoWJDC1iMtXB5iz5fpfSgCTfK8mVBJWxgMomj9ygItGaLDNI16DyGlUwBBVFcW2OwQ1lCn0WqVpIkSHoslLSNcich7A+teMN5h+qEy31s3tfh3NzGk8WUMLFYFraRr/+tqnlPf/iTtH3j428uSTknxutXVwHlabkizET2wqUx2IGN0r6N+UhpxGpxqYZGI0xYLVBCokUObASKw2ZSBBIlA5I2hadaqSSuI6DchxwJZBibRMrI4wUdDQIPPKFXtJaypkDCzRnBLUpxdH9Ec12EZGmuK6HlmEaGfO7bztz4p/sGv2x+gR31hsPvqha7qhMvcARjjTSI4p95uYbYCWmrcmaCUGQwyn2IBTdklRqUAKDQlsHIyRaGiwKYSVGWIRvcXICGYBwDFZmWBFjRYyRGUZqUOC6OVwxTO2EZHbXPO3ZHqZOehw93KQTBTjCQymBljJrW95105mTf/6v2ip753LtvmtyPTGS5wtQCAUWVpYatJoSE/vEKymiI/F9D5nzwNdY12CExErRpb8w2NXudovFWosxXeVYrl62jM6wCJQXIlUO0xCkZyTn9tZYOp6xMpvn2OGUs5ManfpI2eWYrFBposW733Zm8k9/qs3SJcWHrNDFFAPCYK1GujEDwz7rxwr0DGQURx161krCikK6sssj2BRjDNZYhF3tFDddEASgpIMxAqlDbBoQ11rMTy+SLGnEfIFOLDk62+bsrCGLA6RWSCtwJFhLoxUnN71tfvYnapb+Z7XLf2yo8lLhyg8L5VxgrEBYFyMsqWjieSlDfTnWjpTI9YHfqymUBT1V8AoGmXeQSq0SEaKrQxiD1ZY06hBHCZ05SbIkiJqSdlMSRQ6zUxHz5yJWIoN0PBwFyoDCwRh1UBp541vOnv3pt8s/NjAxPLw28Zz3K+zrXOuJFAluBFaTJQmB61DO+5R7JNV+RZBrEuQ0QV6ilMJR8rGBCa0dsiwj6XTQ2tBOXFZq0FhxWFoUtCNIdIKQEoTqipxGY622CfbzUZK9849mlv/tBiaeODJTHB1+jSfCd7iw3cqEFNOVuQy4BJAZlNT4vsULwAsjPM/BW22QUiLA2oA4SYjjmDhJaEUZSSowxgXrgVQYlSBlN2h1By7MPpL4A4szCz+bkZmnDk3ltX2DI3iTcNTWWBliKbC4YCTSym4XmNVkJgLs4y7wmDzUpbKkkF0WWsru92xXORZSoLXFIg6B/WSWmZ/90NRT118XhvrJ2+varrohVlyJcnqEVVhW1Vlrumrzo5qgWO0XEuYxAB6VzqSQOFYirMAialKIB5JO/MVWq3X7u5rNf19jc09dFuT/HO+7ROv8C6XkaiOSi41I1wZSKPBRFpTtqrVaSVAKsm42QGu0MFpbcVoKZ6+Xie86CXf91sLkw+JfYOo/49HZfEU6/voKbDHGGTXCGUTSKxF+KsFIJ1aJXgqEOyd0dratzOFmlp2cmZv7qY/O/uf6j77+H6hRl1xDo3n3AAAAAElFTkSuQmCC', 'iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAc3ElEQVR42u2bebRld1XnP/v3O9Od31zvvRpeqiqVVFVShIAMMoWAHbAbbdRG01HAtl1K+4cKikZt20UvDSigCK222HQvRVHEbpcCYtoQQkCQQGZSSaVSlZpfvXm44xl+v91/nFtTKhFUEHvpeeus++6959579v7t4bu/e//gX45/3od8vX/ghyDcs2XLaAV22qh+dZiybZVsSxqZsQDiqAAjpKbIVysiC9Zwqq8c6rP+5OFt3bX330v+/50CFMx7Z+euy8L8FTnxS6uFfZbVdIeP+raqDmdA4wCLEHmHFU9RCIUPSHOgMK6w4YmeBA/FmM/ooH/nF5bPPPQRcP+kFfDr09OTRWBeQxHcjIQvsOFGK4mVJEoYGTfEjT5RxRHWKkSVGGMEozlGHXlq6HeVQdfRWx3QHUR0eiGusPRTt4GpfsEF+keud/ZjP3e2s/RPSgG/cNVVE9Xu6usDlR+yxu+tV0IqScDojGNsxjIyXWNkukptqgITVWytgg0s6HmLQQcFdAfoxgbd9Q6rCx1WF+HM6Zz1xYLuCgwywASPBbl9v/f+gz85P7/8DVXAL4Cpzsx9jxP9mSDoHqjHKVtmE2a2GWZ21Gns30J15xSViTGohkAO4sAAXkvRPWAMiIFs6O5SQOborQ3YOHyapcOLnH2iz8oxR/usx2UWK/HDuYZvXzp16sNvK7/lH1cB75mZ2WECuS013FIxhWzfkjGzW9myfyut6+ZobB/BtCoQGlDF+wJXDAjEIaKo9yggCiKmvBMBCEEC0HO35vADx8qRNt37jrLy5bMcOZmxdiahGNQ1Ne5Deb/1s7euHTzxj6aAd09OvroRR7+aG7cvHHNcdWWFrXsSpp+/nfquaRgNISwoCoctCiRvQ38F0h4uKyV1RRnPRMEagzeCiyzeBGAjoriOjSoQhiAWqEHP0T0yz5kvHmThkR6PP+rZ6EZYqo+mg+ItP3X21F9+3RVw2+zsmyIb/koj7zZGthbsuD5m7kVTTF5/DUG9BaYLtoNqm3RlFZumWE2RYoD4AohQMYjIRQFAURRvwEmpIBNEiA0xYYwkdYgnwCRgq+h6l6V7jzD/N0sc+XLKwok+BVE7svan3nT8zH//u8hj/y4Xv3fH5E9Fxr/TSFaZ25Vw9Te32P2tO5l44U5MPYC0g+bLFL15BpuniQabhHmGeFf6uNihqSsi5+xfUVEQMCJYwAoYdUgxgKwL6QDXzxBjECtILaG2fZZGq0ZlcwPJPRudXmwz86rX1Orpx7rdv/6aK+Cds7NvjW1+Wz3qh7t2hFzxvJjtr95P49pteMnx3RV08yRpex6fbSI+JfAGgykN7Sm2dt4Cnu41ERBBhifq8S4n77cp0h6iDmMN0fQYzZkKUnSxallZ6dtMwhtf3hoZ3LG5+bmvmQLeOTv9pijUdxmbhbvnqlz54hF2fOc+KnNjkPWgfQa3dhLJugR4AoVQDfIMwj9VAecFvfDC0D0Ur1oKLAMMGd5n5IMuUgywkcNOV2lsHUG7S3gHi53M4CsvvzGeWPpkd/VL/2AF/PzMzKuqER+IgzzZPtfgqueNs/XbdhNsqyJZhp4+ibRPYbWHMRF4QdQi3iLIucUszd2cS/1SRv6LsKOKDOUurzvnKopicAhZ6UUiGFXUdVBSjI0ImjHNbTUqa33StrK6mtuA+MZXtEbvvWNz7cjfWwHvGNu6rR7U/yB2Oru15bnqm2K2f+du4h11pN1Dl05CsYYEigYBzpZfaYghakIR4TNDnlmMVjC2hgQNxESoKioFGAUVJKqArUEWopnFuQD1MdYMXw/rFGrxCpH3WM3J3YAiHxBGAXZkhCRuYFbW6Wz06QzyKJDBc2+sz/7ZHe3VzWeSMXimN14HNqzwjhDZVwlytu5tMfnN20nmmtBdRNfO4AY9bBCixoCGBNqks2xYOuY4cWiDhePr9DoDsrQgikMarTpzu6fZurfK1J4YqRvEWLRTY+HggNOHBpw81mZ5uY1HUa80mk1mdkyxfW+dLVc2qTc3QTfBQ6SGTFOy9hqRWOK925laanPleo+i26XXrewrQv+O18Ebn6mOeMY0+O5dc7dU3eD3sszYfXste26aZu47rgNzBpaO4fsDxEgZmZMq2UKdR+7a4AufPcrJE32iaJTm1HbCep04qZAOBrSXlkiXlzBxm93XNnjhjTtAEu658xinHl2k0wuoTO6gMbUNCSOKwtHd2KC9skyUrTA9ozzvJeNce8MU8aRC1sNRkEfgw4B48ips2uL0R+/n+N2LPHR/j3446jI3eMOtpxY/9FUr4NbZxvhU3Lo7Kfr7JyeFa19cY/frrsdOV0jXDsFgnshVsGGOaoMjDwmf+dMznHioQ23uSp7z7d/JVS95OTNX7sFWYkgSKAq6i0scf+ggD3zi4zx2119Sy9dAQzp2gmtuvJED//rfMLd3P/XZCQgteCVbX2f+xGkev/Ovufejf0Jn/n527qnwr153JTuujSHfwEUZucmQpEEwdgC3EHH49z/L4c+3ObMcMhB7MHW87GfPnFn5qmLAd4zVf9girw9szp79wtaXjNF89izFxmlcbxkNCqIwRlzEwU93+PPfO82xxRbP+97/yHff9svsfe1rae7cA60WUq3joxiSCtH4FJP793Ptt76SPdc/h6NPLhNM7+b7bruNF/3Im5i67gDRlgmoViGOIImwrRYjV+xk98tfwoFv+RbS3PDQ545w6oETjAQFE1c0MLaPtZY8b+MwJDNz+N6AwcIaK8spuGTSEszf3t74m69oAb89U58YhNW7nff75mY8+18Usfv1z8HWe/ilE4jPcSYhciM88uk17vzd42zqNl7x8z/PN7/xjWVh45+hbDdlakPKMN9eXQU1NMZH8WiZNfTSO1MdBknAGzCu4Esf/GP+8hd/gboc4dVvmGHvS2OwIf2gh6qlOr6fYrPB4394Lw/evczy2YjQ1B41lehlP/z448t/qwW8cnLrzbENfsDRl9176sy8cIKR/RP0lk5g/QBLSJCPcObBgr/44DE66Sj/9m238ZzvfyOIoL5ALtKrnityyhwGUqZHRYgrVcJqBfWUaVCHcsvTrZLixaPi2Xb9s2lNjvLwZ+7l9JFFduyMaYwFYHO8U2SgBGMTpBt90sWMleUUKXSiyNLHPtHuPvDUNbkk8ucuuDkvREZHQ5pTwvi+SRisYvJeKQMRbj3iS3ecpb1gedH3/wjXfN8tlEHWI8aAkfPnOZAj+PL9oTDlc4fBYYzHUsJjLx69qLoVETAetMCoB7E4lOtufj3P/+4f5PTpgC9+ok9/yRCoJUQg7UBvgYm9LUYnLfU6QC4q8u9f95RFvyQN3jA7d2BQmBfk6hgdiWlOx4RbEor1BSIKVAXNDE8+cJzjT7Rp7T3AC37gDUBWIhyJnjauqlfEGHoLZ7nv936XKC8onC/NG8GoUKBkIzVe/H3fRWV8+6UEGx6kQLzFGosi4OGG//CDHL3rrzhx8BFOHCy4eqKKDbqIFmh/mXh6B2OzdSYmC05s9BEvL7hhdu7AR84cf+BpFZAa88oAmlYyWhOGZFcLKbrooEuAgFryDcOhezustyu84ke+l2THHLhsKLe5nB2kLHhA2Dh1mk+877eI0xSxFlEDeKx6nOZ0KwnXv/RFVMavKHkS3NCyHJgQtIwd534qmZvh+u+6mdtv+2mOfnGN3fu2YiYErMPlKYFXgl2jVL/cIReHNaYZG14JPHCZC/w2hB73MpGCWgUaLaE1OwK9TQLxpQ97YWO+y/JygG1Nsf+VNw0jSVSSGE8nvOp5s7eiNJKEZlKlGVdoJPHwecR4EtIMQ7yRi/z+HCa2Q6LEDuMIOF8GjL2vuonq+DQbZ1PWT3QwpgqBRdVBv0tz+wi1EUtciXDekxbFy377uc8NL1PA5pYto6p6wKmjWg2p1AIqVYPmbdDSJzU3zJ/YYHUtY+v+q2htnRqCe30GiGFLxUgACDaISp1c9Hf+8IJYg42jixQgpeBEl2N4W17R2DLN9J5raHcsq2fbUAiqijEFmq5Sq3tGxmMqtQjvPRAc2Dy1NnqZC6QhVwTC9sLlVKqGSj0EydCih6BASNHztNcdvUHI3Mw0phri5ZwW9SL/Lx83jz7JypFj5erHMcuPH0LUlXzAUHyj5emNEGbK6bu+SHtxDc0LIGD06qtobds6TJ2XHg6wjRoTc3s5eM+n6HbADRQTl7yiahdMmzjxVCsBq6X2txuyK4DFSxQwonJ1jgkKnxGG5eobk+IoylXQgCzNKQYG70OSyQmI4ksNQC42f+GBP/4wH3/Xe6jWqoRiEXVEopdUglbLXJkbIcw9t//y++iZAYErWO/lfMutP85NP/Hmy+KLB4qhJQRj4/Rz6HUcaTelOgaop9AU49ap1JRa3WAjAxoEsRRXA/dcooAwZ4dGghpPVFGi2IFuImIRDQFBU0uURwSkWFeGKXsZprqgjUCUivXULISuQIYksKoOCQ8ohqwQxqAiWPrUVQjEkuuAOPfD29RLMszFThfoABummDSkGLSHpCogHtGMMFai6gDEYTTBOt1xWQzoR+GUWlfC3CjAhAJFSUOhZSoScRhxQIbZbENeXJBduPzm5OlBzSVMgFwggEtqzJ8HQyJ/O2lpAQrFra0SWCEOIoy15Ye1/CXRC5nI4QjU0Pfh1GUKUNExo2AJsNZegKRQcvk2B+sIIkccKqsnz+B7A1SVgnO1pgzT1AVqSy46S45IEdHy8Vym+Pu035wvqYRuytrJeSo2JAxCZLj6gsEg4Muy2mj5mcLm+Dgbu0wBAYPE4EDBOYcrikuRGAVholSqlpFWlZOHn6C7toGIkAHFJQHwwv+XrKKAP7/iTxVevrIy9OIsYDACnZUVTh4+QjOukgQhYZKUkFw8GEVUERwW8HhSCwPjk8stgBCwKOAKxffzYfpzpQWII6xG2JGAsamI5YWTHPlCWVyF+vTMirkABfACTkrMr0ipCMCJxUlYXutLa1JJcSZDBYw3lwl/cRvoyXvuob8yT6MhSMMRVMsy+hzVDop3ivoQUUGcEFDhaRRQGYiPyrBWBBQ9B4WWbSoUVYNUY+yIoTlWUK9k3Pu//wS/2SVEsOovW6giy8l6KVmWkRUZqcvxRvAi5y1BsajYcqWc4lPFZ13SYpPMZRjvL7TQLuoloorvdPj8n34IKTZpjTnMeA6hh9yhKuAMeBj0M/LMgrcY55BBOrgcCquuglA4Q56BK0CdAV8GFRUBPK2JmGZjwL6ZGo998TM8+ld/wTXf9bpLluhc/GjNzTH7/G8iShK882g6YPP4k5iLJLHqENWyAJKAyV17sA0oTEHcF2o7tl5WttlhfHnyk7czf9/naDSEeguimi+Dt5awXQjxA6XfzcnSCPUWW4lQZPUyBRgfLA5Cg1fodnOygcf1PUE1GVZxHiWjNRkyMuoJtiecPLvI7R94P7te/AIq0zMXbHMo34HvuYUD/+7m0hytYfmB+/nAG24hyLIL1LcUiBZY9QzChNe++78yev2z0cIhGiJhdN5lSqJYy7gzf4o7f+u/EbU32LorpjUeMjKRlA1YpBRNE7Jel2LYehcSNPVUsnzxMhfwkp+AAiMhva4jzwydjRRMXGJwBdWMsBHQmomJaj2m5qqsPXw/H//ld0NvcOHbzsXB0EIlhGqExAFFFJ7P5udOqx6LKxGlWsQESFjBVOpINYZA8FqCHj8MyjrI+PivvYv5B+6nlURcORsQ1ByV8QaoK23EW4yE9HtKnkKv6zAmpjCWgZETlylgNeofSkmL2AR0egXdjpCtCOR90LSMAWJBBjRmLabeZeeuiOlRz2Mf+Sh3/dpvln5jLioPnhLUvfdolqPphbPIoOOqdF2Czw1kRRkc0TIGeY+RMo2ZAugon3rH+7jnD/8PSRKydbZCfdRR3SLYREqX1bBMvRkUZ5TBhmHQV7A5zvSLtCKHLnOBjnCsgZ705Ds7mbK47GgswFhqCeIhVeNAtSAeDRm9os7g8T77d7Z4dKPNp37jNxm4lFe99S1IpY76S0GMApXRFtGenZj0nAtImQEkAG+IJIRG/bzLYWW48lKWQ50ud77nfXzm/f+Lpiij48Lcngq2mTNxRR1MWn6vGkQNfuAYLOR01mAwcJjAoZqejPu9Y5cp4Kqj29b6284+7I3bmUnA6irMrBqyFUuwNQAtzoviRBnbNUJ7cZ2GQn8nZEc2uPd3/gf50gI3/cxPEs/OXRK51HvGtm/nRz/0B0NkeUEzgiktzBvCqRFKTkjxooAlQhicXeSOd/4i93/kw9SIqFdTDlzdwNTajO2ICasKkg4hZAImot/O6XUsmxvDOQxRVHm4ubB3De69lBP8GPP+NfXGVmftTZkNcR3P5ERIkPRpbWuAZAxbuCgeQagnCesLy0zU6rhC6XcLTt/3IE/ecw9TWydozu06X8WJChiLrTWwteZFZ718rV7F1qvnUaxiSlSKcOJTn+cPbn0zxz77KRpFzmQMz76qxsjYJtWtwszeGIn7EKRgwPsA9RGnDi2zccxw7LCjcBHeOJzR3/nR9Sc++7Sk6GuTRr8fmFuwJpYsolIpqNQcjcmAsCYgDpUh4zsoiOoRUVKns7zC+NgIHkPR7bB2fJ4v33E3q5tdpnfuJm41L+THcwjIP4U1FSn9XgUjFoPQO/4kd77zN7j9He8mnz9EJI6pRsQL900xOd7FTGwye/0EpqpgU8SW4zdiInqrnjNfXmflCcvZ04oGlsLqZpD6/3J7u3f2aRXw+l57qdNqvDzG7xZCCudpjESYMGNksoYEfdRmpWmnAi4gGamjVWFzfZ7ttYhaJWFjo4fLlRNfuI/Dd30W7fWZ3D6DbTZLr8h5SsbQsidqysGJ9PQCn//g/+TP3v42Tt91Bw2XIlHB1Jjludc0aCZL+C3rjD23RdS0OFdgTVzSZtaBV1YfXCE/0uTYIUsvAxMJas3dnztx9lcPXhSeL1HAR0C/rVENxci3q1jpD7pECVTrhuZYQlg1YIqy0HCCFgXeKbWRJlEQ011dI2lZRqdGyVOFnpCuLHPws5/m0U99CbMJ0XiD6uTIcArCgQyjpRQsPn6Y+37/j/mLt7+Nh/78o2i7IAgthF32bKty9Z6EsJ5SmbWM72+RTIR4VyCqGBuCCUAiOgs5C4dylk6EnDqVo8biUc2z/Jfe0+7d9xUaIzMTaWzuNoT7cjcgrqQ86/ljTO9O2fm8cUyjDzqALMcPPPgYIUFMQn+pz/GDi3Q3DJYKKwuOE8czVtYCcm0wUEt1Ypzdz7+e6266galvuhYxwvKXHuTe/3snh7/4AGuLi4zQoyIQWMPEpGHnzoixRkFKj7FdCTNXT2GSHOfbw/a7YKIIggjfDznyN6dZPBbzyP1teusJoYQ4r4/mvv2yn5zvLH/F3uCv79r+44HKrxUKPs/ZttOy+xplZp9hel8DpAM2RXOPzwKEBMQgEuA6hrNHFuksbsAgotetcvKscPyMY7NjCfKIwjlcbGluGUM9tFeWIc0JTUBglGqwzsSI58qdk4y1YnLdxI1tsPWqbbRmqzib4TUHn5eYL4ohCMBUWHpkg1MP5TxyMOfYmYyYCokX1PHmHzs9/56vqjf4skr9cGLlNQY76SRkfbVHq9kkMhlhRUnGYzB5Wd5qCZJLYsMRVDzNsYikaul1+igDpiabTI6P0qpHGLdKoAMSFYq1PkWnj7EQRxkTtZwrJyP272qwa3cNW29DM6O+vcrsNSPUpwK8S/GaIc6gRLgYJLQYW2Pl6IAzj6Ssz9d48mgXrxGRNfjCHOxvtt/8ySzrf1UK+GS73b8pCtexwWtFjRGtsL7ao14PcfkytXpIWK8iEiBiSn5Xy86P+gIvBVErpDk9SlSt0O20iSmYahjmpiOmJhPCyONxSKhMjgVcuaPOgasabJ2GpJqThz3i2Yjx/S2aO2Oi2OE1R6xgjEElwochVD02iBic7HPq/pS1000OP9qm6FsiEdSr04K3/PTKyj1/pwmRRrd/cFu9tSfR8FmKJ3cZ6xtLTEzU6a51qVeqhJV6CTnNsEoXuTDyph5jPLVmwuj0CJWq4uigRRcJ+4xPxuzYOsIV0xXmpi3NRh+idXy1S20WZvaPMrGrQdwo8PRBPaIy7CaBixStOhJj6R/rsnTfCr3VFgcfWaW7KQgBAR6X+z/8/NmFXzz4DGzLMyrgIOgLw/yeJIq+1YiZdDIgLzLaa0Kr0sC1V6nGCUE9gaBAjGIc57ub3oAaRcUTWk/cDGluqVCdNJjIkhfgtU8QpEiYk4x5xndW2bJ/lOb2BFPLcdLDSz5sLJkyWw7TpY0DAhvQPrrJ0v1dOisTPHqww/qqIFrFAk6yRweD7hvf2y82/l4zQp/uF5s31GpPWKvfYVUikYBONyfrKmOJIe21ieuWqGmRQMsVwqNeh9YQotgh3PVl2msGVCciWlsCauNQnVLG91QZ2RFTmQpx0YCcFGf8kIMomUTRsh62xmCSCqIRG0fWWXxwg97qFPd/uWB10SGaYHyIinadDH7grQvt+/9BU2J3dDpHbqrXVivWvMqpsUUQ0+8KqyueRn2adNAn0Jy4FSM1QXyO0bJ6K2vyAJUA1OLFlHBUCiRUwrolaoaQeNQWJdM/nB0uKVQwWk6N+RAkMARJnbxdcOyhJRaecCwtVHjo4Q7r6xGiZeq0QZR7Z9/8Y6fPfPhrMid4e7vzpVc2GoNAwhtVjMkkJO1XWFrqglqKviftpCRJTJjUSmuwKWKzkk9E8dgS/qkfcsMGj8Ej6PC5qlw0OepBFD9kVcMowPhRNo8qZx5YpHu2wckjMYcOtRkMYoyJsIHgRIpMzM/9+Mkj7/2aTorevtn+3MviVqqBvNwExoYa4Z2ytLRBtw0mS0hXMqSICJMEWwsRk2PEI2Y4FCGKuYjaUtXLaF/VEh0aYzGmgg2aaC+kf2TA0sMbLB1xrJ2tc+Qxx4njDu8SjIQYUbyaPC/4z289cfydX5dZ4Tt6G3/9okplKdLihkiyuHTLiH4XluYHdNvCoK10lwf4TlnRBdUatlLDJIINFWsVMR4jHhsoxirGeEwwfM8KIVVMVmWwETB/aIPlx1MGTyZ0VyKOHutz6GiP1U0DEiAiBCKoSruf5m+59cyZX/+6j8v/yrbJV1dEf9VY2Zf7CCWkEIfTHpUwZ2Y8Zvtsi2gmI55wNMctzQlDUlFsbBExGGuG80Qe7xzee/Jen35vQG8R/Ial347obkR0NwOWFzMWFzv0UsCGWKsY50ACvIaPOg3e8hPHj3/9x+Uv3jBB7G/zWrkFIkltjoonKBxBVlANA5qtgKTpGR2zVJuepJIRVwuCwBKG4TmjxxWO3BdkWUGWO/K+ZdCLaa8HLJ51tDtQeC35wiHwqqtDfa4drx9yPvzZW+fn//E2TFy8ZWZkZtv3hEH8MyrmQCFlZ8l4MF6HYwUpEqQEYUZSEeLEEkURcRQjZojqVBmkKbkrSNOMtB+QZoaiEKCCiMWrQ4wy7Pzhcn3YaPH2lfn5b8yWmYuPd83MTAQmeH0g/FBgZG/hHU5BCbAYkAJPVkJlVVSH/cNzVLcYvHqcKtZYxNhyyEodqh6DYH2IEQNiHstd8f7MF9/4TVNPPT4wPT05MOY1Oe5mJ/ICa23LDtug56T1emmbW4ZEuaoOJwUdGIcRj8EMG9OyEWv4hTzN/6jo+4/9WOfsP61tc0+/cXLiugzzCkz4UhMEz/J5uqMSRVbEoIXHaNkM9YGAtahzOKcY8aQ4Z8WckIKHBPlMNLB3/qfl4w/KP8DUv7FbZ3ftGs276ztHo+hq9XZbJrql8DpmxMQEQs+7NFJdTVQWLHpqI7SHQhM/efjo0bX38/XdOvsvxz/34/8B0lXTvGcdgPsAAAAASUVORK5CYII=')
@lru_cache(maxsize=5)
def chester_asset(index):
    return pygame.image.load(_asset_io.BytesIO(_asset_base64.b64decode(_CHESTER_ICONS[index])),'chester_icon.png').convert_alpha()
@lru_cache(maxsize=6)
def chester_icon(kind):
    icon=pygame.transform.smoothscale(chester_asset(0 if kind==5 else kind),(32,32))
    return purple_tint(icon) if kind==5 else icon
def draw_chester_icon(p,x,y):
    if p.super_charge>=100:smooth_draw132.rect(screen,(255,211,72),(x-2,y-2,36,36),2,border_radius=7)
    screen.blit(chester_icon(chester_kind(p)),(x,y))

# ===== Chester / reusable fixed slow, fear, poison and candy effects (11.1) =====
CHESTER_SUPERS=('캔디 팝','왕사탕','살미아키','팝핑 캔디','박하 사탕')
CHESTER_COLORS=((255,124,90),(244,95,164),(156,208,75),(255,184,81),(113,233,150))
CHESTER_RANGE=249.9
CHESTER_BELL_WIDTH=20.1
CHESTER_BELL_SPEED=330.
CHESTER_CHARGE=15.075
CHESTER_FEAR_TIME=2.
CHESTER_BOMB_FLIGHT=31/30 # approximately 31 frames in the 30 fps reference recording
CHESTER_HYPER_FIELD_DELAY=1.
CHESTER_HYPER_FIELD_DURATION=4.
CHESTER_SLOW=350/6 # same official-to-world conversion as Chester base speed
CHESTER_SPEED_BUFF=150/6

def fear_active(f):return getattr(f,'fear_left',0.)>1e-9

def apply_fixed_slow(f,seconds):
    if not f.alive or getattr(f,'invulnerable_timer',0)>0 or cc_immune63(f):return
    f.fixed_slow_left=max(getattr(f,'fixed_slow_left',0.),seconds)

def apply_fear(f,origin,seconds=CHESTER_FEAR_TIME):
    if not f.alive or getattr(f,'invulnerable_timer',0)>0 or poco_immune(f) or getattr(f,'edgar_cc',0)>0:return
    # Preserve terrain traversal for an airborne or wall-phasing actor.
    f.fear_pass=bool(getattr(f,'mortis_bat',False))
    f.fear_origin=pygame.Vector2(origin);f.fear_left=max(getattr(f,'fear_left',0.),seconds)
    if getattr(f,'big_brawler',False):f.fear_left=min(f.fear_left,BIG_STUN_CAP)
    if isinstance(f,Fighter):
        cancel_for_float(f)
        f.windmill=0.;f.root_timer=0.
        if getattr(f,'pve_robot',False):f.pattern=None;f.dash_remaining=0.
    add_popup(f.pos,'공포!',(219,151,255))

def fixed_speed(f,speed):
    if getattr(f,"surge_fast",0)>0:speed*=1.5
    if getattr(f,"damian_fast",0)>0:speed*=1.5/1.2 if hyper_on(f) else 1.3
    if getattr(f,'spark_speed_left',0)>0:speed*=1.2
    if getattr(f,'spark_slow_left',0)>0 or getattr(f,'spark_trail_slow',False):speed*=slow_scale(f,.8)
    if getattr(f,'fixed_slow_left',0)>0 or getattr(f,'candy_field_slow',False):
        # Retain the shared Big Game resistance to movement debuffs.
        limit=CHESTER_SLOW
        if getattr(f,'big_brawler',False):limit=speed-(max(0.,speed-limit)*BIG_SLOW_REMAIN)
        speed=min(speed,limit)
    return max(0.,speed)

def fear_step(f,dt,obstacles):
    if not fear_active(f):return False
    step=min(dt,f.fear_left)
    if f.alive:
        d=direction(f.fear_origin,f.pos);old=f.pos.copy()
        if is_floating(f) or getattr(f,'fear_pass',False):
            speed=fixed_speed(f,f.speed*(1.2 if hyper_on(f) else 1.))
            f.pos=clamp_actor(f.pos+d*speed*step,movement_radius(f))
        elif isinstance(f,Fighter):f._move74(d.x,d.y,step,obstacles)
        else:f.pos=move_circle(f.pos,d*fixed_speed(f,f.speed)*step,movement_radius(f),obstacles)
        if hasattr(f,'velocity5'):f.velocity5=(f.pos-old)/max(step,1e-6)
    f.fear_left=max(0.,f.fear_left-dt)
    if not fear_active(f):
        if getattr(f,'fear_pass',False) and not is_floating(f):f.pos=recover_actor_position(f.pos,movement_radius(f),obstacles)
        f.fear_pass=False
    return True

def clear_candy_status(f):
    f.fear_left=0.;f.fear_pass=False;f.fixed_slow_left=0.;f.candy_field_slow=False

def chester_angles(stack,enhanced):
    count=stack*(2 if enhanced else 1)
    spread=max(13.5,27.*(stack-1)) if enhanced else 13.5*(stack-1)
    return [(i/(count-1)-.5)*spread for i in range(count)] if count>1 else [0.]

def chester_roll(previous=None):return random.choice([i for i in range(5) if i!=previous])

def chester_kind(f):return 5 if hyper_on(f) else f.chester_super

def chester_snapshot(f):return hyper_damage(f)*attack_scale(f)*(1.2 if getattr(f,'chester_buff',None)==1 else 1.)

def chester_raw(owner,damage,scale):
    # The shared damage engine applies cube/giant/shadow scaling. Preserve its
    # cast-time value even if the owner later changes form, buffs or cube count.
    return damage*scale/max(1e-9,attack_scale(owner))

def chester_charge(owner,amount,extra=0.):
    if not owner.alive or is_shadow(owner):return
    normal_charge(owner,amount)
    if extra:
        totem=1.5 if any(isinstance(t,Totem) and t.alive and t.team==owner.team and distance(t.pos,owner.pos)<=t.range for t in current_totems) else 1.
        owner.super_charge=min(100.,owner.super_charge+extra*charge_scale(owner)*totem*(1.1 if getattr(owner,'music_buff',0)>0 else 1.))

class ChesterPoison:
    def __init__(self,owner,target,damage,scale,remaining,charge=0.,purple=False):
        self.owner=owner;self.target=target;self.team=owner.team;self.pos=target.pos.copy();self.radius=20
        self.damage=damage;self.scale=scale;self.remaining=remaining;self.charge=charge;self.timer=1.;self.life=remaining;self.purple=purple
    def update(self,dt,obstacles,fighters,bears):
        t=self.target
        if not t.alive or poco_immune(t) or getattr(t,'respawn_protection',0)>0 or getattr(t,'chester_life_id',0)!=self.life_id:return False
        self.pos=t.pos.copy();self.timer-=dt
        while self.remaining and self.timer<=1e-8:
            self.timer+=1.;self.remaining-=1
            if dot_hurt127(t,chester_raw(self.owner,self.damage,self.scale),self.owner)>0:chester_charge(self.owner,self.charge)
            if not t.alive:return False
        return self.remaining>0
    def draw(self):
        img=chester_puff(self.purple,(pygame.time.get_ticks()//90)%8)
        screen.blit(img,img.get_rect(center=self.pos))

def chester_poison(owner,t,damage,scale,remaining,charge=0.,immediate=False,purple=False):
    if not t.alive or poco_immune(t) or getattr(t,'respawn_protection',0)>0:return
    if immediate:
        if t.hurt(chester_raw(owner,damage,scale),owner)<=0:return
        chester_charge(owner,charge)
    if t.alive:
        obj=ChesterPoison(owner,t,damage,scale,remaining,charge,purple);obj.life_id=getattr(t,'chester_life_id',0);current_new_shots.append(obj)

class ChesterProjectile:
    """Shared swept collision for bells, Jawbreaker and the expanding poison fan."""
    def __init__(self,owner,heading,kind='bell',damage=1340.,scale=1.,bonus=None,extra=0.):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.origin=self.pos.copy();self.kind=kind
        self.damage=damage;self.scale=scale;self.bonus=bonus;self.extra=extra;self.hit_targets=set();self.objective_hits=set()
        self.radius=10.05 if kind=='bell' else 15. if kind=='jaw' else 9.
        self.speed=330. if kind=='bell' else 300. if kind=='jaw' else 200.
        self.reach=249.9 if kind=='bell' else 260.1 if kind=='jaw' else 170.1
        self.vel=pygame.Vector2(heading)*self.speed;self.life=self.reach/self.speed;self.pierce=kind=='poison'
        self.purple=kind=='bell' and hyper_on(owner)
        self.color=(190,105,255) if self.purple else (255,206,73) if kind=='bell' else (246,109,172) if kind=='jaw' else (166,218,84)
    def update(self,dt,obstacles,fighters,bears):
        step=min(dt,max(0.,self.life));a=self.pos.copy();b=a+self.vel*step;self.life-=step
        wall_t,wall=first_wall_hit(a,b,self.radius,obstacles)
        barrier=windmill_contact(self,a,b,fighters);limit=min(1.,wall_t if wall_t is not None else 1.,barrier if barrier is not None else 1.)
        hits=projectile_contacts(self,a,b,fighters+bears,active_objectives,limit,wall is not None or barrier is not None)
        self.pos=a.lerp(b,limit)
        for t,k,target in hits:
            raw=chester_raw(self.owner,self.damage,self.scale)
            if k==1:
                self.objective_hits.add(id(target));area_objective(self.owner,target,raw)
            elif k==2:
                self.hit_targets.add(target);target.hurt(raw,self.owner)
            else:
                self.hit_targets.add(target)
                if getattr(target,'deflect',0)>0:target.charge_super(5);return False
                if self.kind=='poison':chester_poison(self.owner,target,580.,self.scale,7,7.25,True,False)
                else:
                    actual=target.hurt(raw,self.owner)
                    if actual>0:
                        chester_charge(self.owner,CHESTER_CHARGE if self.kind=='bell' else 5.,self.extra)
                        if self.kind=='jaw' and not cc_immune63(target) and getattr(target,'invulnerable_timer',0)<=0 and hasattr(target,'stun_timer'):target.stun_timer=max(target.stun_timer,BIG_STUN_CAP if getattr(target,'big_brawler',False) else 1.)
                        if self.bonus=='slow':apply_fixed_slow(target,1.5)
                        elif self.bonus=='poison':chester_poison(self.owner,target,560.,self.scale,2)
                        elif self.bonus=='heal':heal_fighter(self.owner,actual*.5,reason='lifesteal',source=self.owner)
            if not self.pierce:
                self.pos=a.lerp(b,t);chester_spark(self.pos,self.purple,self.kind);return False
        if wall is not None or barrier is not None:chester_spark(self.pos,self.purple,self.kind)
        return self.life>1e-9 and wall is None and barrier is None and ARENA.collidepoint(self.pos)
    def draw(self):
        d=self.vel.normalize() if self.vel.length_squared() else pygame.Vector2(1,0)
        traveled=self.pos.distance_to(self.origin)
        for i in (3,2,1):
            if traveled>=i*9:
                p=self.pos-d*i*9;img=chester_candy_art(self.kind,self.purple,i)
                screen.blit(img,img.get_rect(center=p))
        img=chester_candy_art(self.kind,self.purple,0)
        screen.blit(img,img.get_rect(center=self.pos))

@lru_cache(maxsize=32)
def chester_candy_art(kind,purple,trail=0):
    r=15 if kind=='jaw' else 10
    size=2*(r+10);s=pygame.Surface((size,size),pygame.SRCALPHA);c=pygame.Vector2(size/2,size/2)
    base=(180,86,251) if purple else (245,112,174) if kind=='jaw' else (255,191,58)
    light=(236,184,255) if purple else (255,244,169)
    for pad,alpha in ((8,18),(5,36),(2,65)):draw134.circle(s,(*base,alpha),c,r+pad)
    draw134.circle(s,(76,37,98),c,r+1)
    draw134.circle(s,base,c,r-1)
    draw134.arc(s,light,(c.x-r+3,c.y-r+3,2*r-6,2*r-6),.4,4.8,2)
    for i in range(3):
        q=c+pygame.Vector2(r*.48,0).rotate(i*120)
        draw134.circle(s,(220,134,255) if purple else (254,94,148),q,max(2,r//4))
    draw134.circle(s,(255,250,235),c+(-r*.27,-r*.35),max(2,r//4))
    if trail:s.set_alpha(105-trail*24)
    return s

class ChesterCandySpark(Effect):
    def __init__(self,pos,purple,kind):
        super().__init__(pos,35 if kind=='jaw' else 23,(199,117,255) if purple else (255,198,77),.27,2)
        self.purple=purple
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1)
        for i in range(6):
            q=self.pos+pygame.Vector2(1,0).rotate(i*60+u*30)*(6+u*self.radius)
            c=self.color if i%2==0 else ((239,193,255) if self.purple else (255,110,164))
            if i%2:smooth_draw132.circle(screen,c,q,max(1,round(4*(1-u))))
            else:CombatVisuals.star(screen,q,max(1,round(6*(1-u))),c)

def chester_spark(pos,purple,kind):
    # Fixed visual budget; no collision or damage depends on these effects.
    if len(current_effects)<240:current_effects.append(ChesterCandySpark(pos,purple,kind))

@lru_cache(maxsize=40)
def chester_puff(purple,frame):
    s=pygame.Surface((64,64),pygame.SRCALPHA)
    base=(166,84,244) if purple else (104,191,61);light=(225,171,255) if purple else (190,241,110)
    for i,(x,y,r) in enumerate(((21,29,19),(39,23,18),(44,38,16),(26,43,16),(33,33,20))):
        shift=round(math.sin(frame*math.tau/8+i)*3)
        draw134.circle(s,(*base,90),(x+shift,y),r+3)
        draw134.circle(s,(*base,185),(x+shift,y),r)
        draw134.circle(s,(*light,100),(x+shift-3,y-4),max(3,r//2))
    return s

class ChesterPoisonFan:
    def __init__(self,owner,heading,scale,purple=False):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.origin=self.pos.copy();self.heading=pygame.Vector2(heading);self.scale=scale;self.radius=171.;self.reach=170.1;self.distance=0.;self.life=self.reach/200.;self.hit_targets=set();self.objective_hits=set();self.purple=purple
    def update(self,dt,obstacles,fighters,bears):
        self.distance=min(self.reach,self.distance+200*dt);self.life=max(0.,self.life-dt)
        def reached(p,r):
            offset=p-self.origin;length=offset.length()
            return length<=self.distance+r and (length<1e-9 or abs((self.heading.angle_to(offset)+180)%360-180)<=25+math.degrees(math.asin(min(1.,r/max(length,1e-9))))) and not wall_blocks(self.origin,p,obstacles)
        for t in fighters+bears:
            if t.alive and t.team!=self.team and t not in self.hit_targets and reached(t.pos,t.radius):
                self.hit_targets.add(t);chester_poison(self.owner,t,580.,self.scale,7,7.25,True,self.purple)
        for o in active_objectives:
            if id(o) not in self.objective_hits and o.get('hp',0)>0 and o['team']!=self.team and reached(o['pos'],o['r']):
                self.objective_hits.add(id(o));area_objective(self.owner,o,chester_raw(self.owner,580.,self.scale));current_new_shots.append(ChesterObjectivePoison(self.owner,o,self.scale,self.purple))
        for t in enemy_devices(self.team):
            if t not in self.hit_targets and reached(t.pos,t.radius):self.hit_targets.add(t);t.hurt(chester_raw(self.owner,580.,self.scale),self.owner)
        return self.life>1e-8
    def draw(self):
        frame=(pygame.time.get_ticks()//90)%8
        for frac,count in ((.45,5),(.72,7),(1.,9)):
            for i in range(count):
                q=self.origin+self.heading.rotate(-25+50*i/(count-1))*self.distance*frac
                img=chester_puff(self.purple,(frame+i)%8);screen.blit(img,img.get_rect(center=q))

class ChesterObjectivePoison:
    def __init__(self,owner,obj,scale,purple=False):self.owner=owner;self.team=owner.team;self.obj=obj;self.pos=obj['pos'];self.radius=15;self.scale=scale;self.life=7.;self.left=7;self.timer=1.;self.purple=purple
    def update(self,dt,obstacles,fighters,bears):
        self.timer-=dt;self.life-=dt
        while self.left and self.timer<=1e-8 and self.obj.get('hp',0)>0:
            self.left-=1;self.timer+=1.;area_objective(self.owner,self.obj,chester_raw(self.owner,580.,self.scale))
        return self.left>0 and self.obj.get('hp',0)>0
    def draw(self):
        c=(162,221,88) if not self.purple else (183,108,255);core=(233,255,188) if not self.purple else (239,194,255)
        for dx,dy,rr in ((-18,0,12),(0,-10,14),(18,1,12),(-7,13,11),(12,14,10)):
            smooth_draw132.circle(screen,c,self.pos+pygame.Vector2(dx,dy),rr,2)
        smooth_draw132.circle(screen,core,self.pos,7)

class ChesterField:
    def __init__(self,owner,pos,scale,damage=320.,duration=10.,radius=90.,style=None):
        self.owner=owner;self.team=owner.team;self.pos=pygame.Vector2(pos);self.scale=scale;self.damage=damage;self.life=duration;self.radius=radius;self.timer=1.;self.ticks=round(duration)
        self.style=style or ('damage' if damage else 'slow')
    def update(self,dt,obstacles,fighters,bears):
        self.life-=dt;self.timer-=dt
        while self.ticks and self.timer<=1e-8:
            self.timer+=1.;self.ticks-=1
            if self.damage:
                raw=chester_raw(self.owner,self.damage,self.scale)
                for f in fighters+bears:
                    if f.alive and f.team!=self.team and area_contains(self.pos,self.radius,f.pos,f.radius) and f.hurt(raw,self.owner)>0:chester_charge(self.owner,4.)
                for o in active_objectives:
                    if objective_area_contains(self.pos,self.radius,o):area_objective(self.owner,o,raw)
                damage_devices_area(self.owner,self.pos,self.radius,raw)
        return self.life>1e-8
    def draw(self):
        screen.blit(chester_field_art(round(self.radius),self.style),self.pos-pygame.Vector2(self.radius,self.radius))

@lru_cache(maxsize=16)
@cache_render_asset134
def chester_field_art(r,style):
    s=pygame.Surface((2*r+1,2*r+1),pygame.SRCALPHA);p=pygame.Vector2(r,r)
    c,light=((150,70,245),(241,185,255)) if style=='hyper' else ((38,130,235),(172,235,255))
    draw134.circle(s,(*c,90),p,r)
    for offset,alpha,width in ((0,235,3),(5,100,5),(11,130,2)):
        draw134.circle(s,(*light,alpha),p,max(1,r-offset),width)
    if style!='slow':
        points=[p+pygame.Vector2(0,-r*.77*(1 if i%2==0 else .43)).rotate(i*36) for i in range(10)]
        draw134.polygon(s,(*c,125),points);draw134.polygon(s,(*light,230),points,3)
    for i in range(24):
        q=p+pygame.Vector2(r*.86*math.sqrt((i+.5)/24),0).rotate(i*137.5)
        if i%3==0:CombatVisuals.star(s,q,5,(*light,220))
        elif i%3==1:draw134.circle(s,(*light,200),q,3)
        else:draw134.rect(s,(*light,190),(q.x-3,q.y-2,6,4),border_radius=2)
    return s

class ChesterTrapBurst(Effect):
    def __init__(self,pos,kind):
        color=(255,133,78) if kind=='damage' else (111,194,255) if kind=='slow' else (201,121,255)
        super().__init__(pos,82,color,.55 if kind!='slow' else .75,4);self.kind=kind
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1);p=self.pos;r=self.radius*(.35+.8*u)
        core=(255,228,160) if self.kind=='damage' else (220,240,255) if self.kind=='slow' else (239,192,255)
        smooth_draw132.circle(screen,(*self.color[:3],60),p,r)
        smooth_draw132.circle(screen,self.color,p,r,3)
        if self.kind in ('damage','hyper'):
            if self.kind=='hyper':core=(239,192,255)
            for i in range(8):
                d=pygame.Vector2(1,0).rotate(i*45);q=p+d*r*.62
                smooth_draw132.line(screen,core,q-d*10,q+d*6,3)
            for i in range(5):CombatVisuals.star(screen,p+pygame.Vector2(1,0).rotate(i*72+u*60)*r*.35,7,core)
        elif self.kind=='slow':
            for i in range(6):
                d=pygame.Vector2(1,0).rotate(i*60+u*80);q=p+d*r*.45;side=pygame.Vector2(-d.y,d.x)
                smooth_draw132.line(screen,core,q-d*8,q+d*8,2);smooth_draw132.line(screen,core,q+d*3-side*4,q+d*8,2);smooth_draw132.line(screen,core,q+d*3+side*4,q+d*8,2)
        else:
            draw_fear_ghost(screen,p,18)
            for i in range(6):
                d=pygame.Vector2(1,0).rotate(i*60);q=p+d*(r*.55)
                draw_fear_ghost(screen,q,7)

@lru_cache(maxsize=32)
@cache_render_asset134
def chester_round_cloud_art(radius,frame):
    """Symmetric 6-tile poison cloud. All animation frames use a square disk."""
    r=int(radius);size=2*r+1;p=pygame.Vector2(r,r)
    img=pygame.Surface((size,size),pygame.SRCALPHA)
    phase=frame/15.;fade=min(1.,(1-phase)*4)
    # Keep equal horizontal/vertical extents, and scale both axes together.
    reach=max(1,round(r*(.70+.30*min(1.,phase*5))))
    for fraction,alpha in ((1.,55),(.94,85),(.83,110),(.62,135)):
        draw134.circle(img,(169,87,244,round(alpha*fade)),p,max(1,round(reach*fraction)))
    # Fourfold rotational symmetry: no compressed vertical axis or directional bias.
    for ring,count,ratio in ((0,4,.24),(1,8,.52),(2,12,.76)):
        puff_size=max(16,16*round(reach*(.52 if ring==0 else .43 if ring==1 else .37)/16))
        puff=chester_burst_puff_art(True,puff_size,max(1,min(7,round(fade*7))))
        for i in range(count):
            q=p+pygame.Vector2(reach*ratio,0).rotate(i*360/count+ring*15+phase*22)
            img.blit(puff,puff.get_rect(center=q))
    # Clip puffs to the same circular extent; the cloud is never an ellipse.
    mask=pygame.Surface((size,size),pygame.SRCALPHA)
    draw134.circle(mask,(255,255,255,255),p,reach)
    img.blit(mask,(0,0),special_flags=pygame.BLEND_RGBA_MULT)
    return img

class ChesterCloudEffect(Effect):
    def __init__(self,pos,radius,purple=False,duration=1.0):
        super().__init__(pos,radius,(183,108,255) if purple else (162,221,88),duration,4);self.purple=purple
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1)
        if self.purple:
            img=chester_round_cloud_art(round(self.radius),min(15,round(u*15)))
            screen.blit(img,img.get_rect(center=self.pos));return
        frame=(pygame.time.get_ticks()//90)%8
        for i in range(27):
            q=self.pos+pygame.Vector2(self.radius*.86*math.sqrt((i+.5)/27)*(.45+.55*u),0).rotate(i*137.5+u*25)
            img=chester_puff(self.purple,(frame+i)%8);screen.blit(img,img.get_rect(center=q))

class ChesterDelayedField:
    def __init__(self,owner,pos,scale,delay=CHESTER_HYPER_FIELD_DELAY):
        self.owner=owner;self.team=owner.team;self.pos=pygame.Vector2(pos);self.scale=scale;self.life=self.duration=delay
    def update(self,dt,obstacles,fighters,bears):
        self.life-=dt
        if self.life<=1e-8:
            current_new_shots.append(ChesterField(self.owner,self.pos,self.scale,duration=CHESTER_HYPER_FIELD_DURATION,style='hyper'))
            return False
        return True
    def draw(self):
        u=clamp(self.life/max(1e-6,self.duration),0,1)
        smooth_draw132.circle(screen,(240,191,255),self.pos,12+round((1-u)*16),2)
        smooth_draw132.circle(screen,(169,86,244),self.pos,22+round((1-u)*28),2)

@lru_cache(maxsize=48)
@cache_render_asset134
def chester_wrapped_bomb_art(purple,frame):
    """Wrapped candy with a flickering aura, drawn once per animation frame."""
    s=pygame.Surface((100,100),pygame.SRCALPHA);c=pygame.Vector2(50,50)
    dark,base,light=((88,26,159),(170,65,248),(245,208,255)) if purple else ((146,49,48),(250,112,81),(255,239,161))
    for r,a in ((40,16),(33,34),(26,64)):draw134.circle(s,(*base,a),c,r)
    for i in range(7):
        d=pygame.Vector2(1,0).rotate(i*360/7+frame*15);side=pygame.Vector2(-d.y,d.x)
        reach=29+6*math.sin(i*2+frame*math.tau/12)
        draw134.polygon(s,(*base,190),[c+d*12-side*9,c+d*reach+side*5,c+d*(reach+3)-side*2,c+d*20+side*10])
    # Crimped paper twists on either side of the round candy.
    for sign in (-1,1):
        pts=[c+(sign*11,-7),c+(sign*30,-14),c+(sign*27,0),c+(sign*30,13),c+(sign*11,7)]
        draw134.polygon(s,dark,pts);draw134.polygon(s,base,[c+(sign*13,-5),c+(sign*27,-10),c+(sign*24,0),c+(sign*27,9),c+(sign*13,5)])
        draw134.line(s,light,c+(sign*17,-3),c+(sign*25,-7),2)
    draw134.circle(s,dark,c,18);draw134.circle(s,base,c,15);draw134.circle(s,light,c,11)
    draw134.arc(s,(255,255,246),(43,43,14,14),.3,4.8,3)
    CombatVisuals.star(s,c+(-6,-7),6,(255,255,255))
    return s

@lru_cache(maxsize=96)
@cache_render_asset134
def chester_burst_puff_art(purple,size,fade):
    s=pygame.Surface((size,size),pygame.SRCALPHA);c=size/2
    base,light=((168,87,244),(222,176,255)) if purple else ((255,126,74),(255,213,135))
    a=round(255*fade/7)
    for x,y,r in ((-.17,.04,.23),(.05,-.16,.23),(.18,.09,.23),(-.04,.18,.23),(0,0,.29)):
        p=(round(c+x*size),round(c+y*size));draw134.circle(s,(*base,a),p,max(1,round(r*size)))
        draw134.circle(s,(*light,a), (p[0]-round(size*.025),p[1]-round(size*.035)),max(1,round(r*size*.79)))
    return s

class ChesterBombBurst(Effect):
    """Render-only radial smoke and candy fragments, separate from hit radius."""
    def __init__(self,pos,purple):
        super().__init__(pos,225 if purple else 95,(195,100,255) if purple else (255,160,80),1.35 if purple else .72,4);self.purple=purple
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1);p=self.pos
        reach=180 if self.purple else 60
        light=(238,207,255) if self.purple else (255,237,171)
        if u<.22:
            r=max(2,round(reach*(.12+u*2.8)))
            smooth_draw132.circle(screen,light,p,r,3);CombatVisuals.star(screen,p,max(2,round(r*.7)),(255,250,255))
        if self.purple:
            cloud=chester_round_cloud_art(180,min(15,round(u*15)))
            screen.blit(cloud,cloud.get_rect(center=p))
        for i in range(0 if self.purple else 8):
            d=pygame.Vector2(1,0).rotate(i*137.5)
            q=p+d*reach*(.14+.82*(1-(1-u)**3))*(.72+.28*math.sin(i*2.4)**2)
            size=16*max(1,round((reach*(.24+.19*math.sin(math.pi*u)))/16))
            fade=max(1,min(7,round(7*min(1,(1-u)*3))))
            img=chester_burst_puff_art(self.purple,size,fade);screen.blit(img,img.get_rect(center=q))
        if u<.72:
            for i in range(10):
                q=p+pygame.Vector2(1,0).rotate(i*36+u*28)*reach*(.15+.8*u)
                if i%2:CombatVisuals.star(screen,q,max(1,round(9*(1-u))),light)
                else:
                    smooth_draw132.polygon(screen,(158,220,255) if self.purple else (255,113,153),[q+(0,-5),q+(4,0),q+(0,5),q+(-4,0)])

class ChesterBomb:
    def __init__(self,owner,target,enhanced):
        self.owner=owner;self.team=owner.team;self.start=owner.pos.copy();self.end=bounded_point(aimed_point(owner,target,189.9));self.pos=self.start.copy();self.shadow=self.end.copy();self.radius=60.;self.duration=CHESTER_BOMB_FLIGHT;self.life=self.duration;self.enhanced=enhanced;self.scale=chester_snapshot(owner)
    def update(self,dt,obstacles,fighters,bears):
        self.life=max(0.,self.life-dt)
        u=1-self.life/self.duration
        self.pos=self.start.lerp(self.end,u)
        if self.life>1e-8:return True
        raw=chester_raw(self.owner,3200.,self.scale)
        destroy_area(self.pos,60,obstacles)
        if len(current_effects)<240:current_effects.append(ChesterBombBurst(self.pos,self.enhanced))
        for t in fighters+bears:
            if t.alive and t.team!=self.team and area_contains(self.pos,60,t.pos,t.radius):
                if t.hurt(raw,self.owner)>0:
                    chester_charge(self.owner,32.)
                    if t.alive and not cc_immune63(t) and getattr(t,'invulnerable_timer',0)<=0:t.pos=move_circle(t.pos,direction(self.pos,t.pos)*30*knockback_scale(t),movement_radius(t),obstacles)
        for o in active_objectives:
            if objective_area_contains(self.pos,60,o):area_objective(self.owner,o,raw)
        damage_devices_area(self.owner,self.pos,60,raw);add_effect(self.pos,60,(190,104,255) if self.enhanced else (255,152,70),.5,6)
        if self.enhanced:
            for t in fighters+bears:
                if t.alive and t.team!=self.team and area_contains(self.pos,180,t.pos,t.radius):chester_poison(self.owner,t,580.,self.scale,7,7.25,True,True)
            for o in active_objectives:
                if o.get('hp',0)>0 and o['team']!=self.team and objective_area_contains(self.pos,180,o):area_objective(self.owner,o,chester_raw(self.owner,580.,self.scale));current_new_shots.append(ChesterObjectivePoison(self.owner,o,self.scale,True))
            current_new_shots.append(ChesterDelayedField(self.owner,self.pos,self.scale))
        return False
    def draw(self):
        u=clamp(1-self.life/self.duration,0,1);height=56.
        p=self.pos-pygame.Vector2(0,4*height*u*(1-u))
        # Soft ground shadow and landing indicator; no change to collision geometry.
        smooth_draw132.ellipse(screen,(79,49,83),(self.pos.x-16,self.pos.y-6,32,12),2)
        ring=(194,120,255) if self.enhanced else (255,185,94)
        smooth_draw132.circle(screen,ring,self.end,60,2)
        for i in (4,3,2,1):
            trail=u-i*.065
            if trail<=0:continue
            q=self.start.lerp(self.end,trail)-pygame.Vector2(0,4*height*trail*(1-trail))
            img=chester_burst_puff_art(self.enhanced,32,5-i);screen.blit(img,img.get_rect(center=q))
        frame=round(u*24)%12
        img=chester_wrapped_bomb_art(self.enhanced,frame);screen.blit(img,img.get_rect(center=p))

class ChesterTrap(DamageableDevice):
    def __init__(self,owner,point,fake=False):
        self.owner=owner;self.team=owner.team;self.start=owner.pos.copy();self.end=pygame.Vector2(point);self.pos=self.start.copy();self.fake=fake;self.radius=12;self.hp=self.max_hp=3600*summon_scale(owner);self.alive=True;self.flight=1.;self.jump=-1.;self.scale=chester_snapshot(owner);self.kind_hint=None
    def hidden(self):return self.flight<=0 and self.jump<0
    def hurt(self,damage,attacker=None):
        if self.flight>0 or not self.alive or (attacker is not None and attacker.team==self.team):return 0.
        actual=min(self.hp,max(0.,damage*attack_scale(attacker)))
        self.hp-=actual
        if self.hp<=0:self.hp=0.;self.alive=False
        return actual
    def update(self,fighters,dt):
        if not self.alive:return
        if self.flight>0:
            elapsed=min(self.flight,dt);self.flight=max(0.,self.flight-elapsed);dt-=elapsed
            self.pos=self.start.lerp(self.end,1-self.flight)
            if self.flight>1e-8:return
            self.flight=0.
        if self.jump<0:
            if any(t.alive and t.team!=self.team and area_contains(self.pos,60,t.pos) for t in fighters+active_bears):self.jump=.5
            else:return
        self.jump=max(0.,self.jump-dt)
        if self.jump>1e-8:return
        self.alive=False
        if self.fake:return
        kind=random.randrange(3);self.kind_hint=('damage','slow','fear')[kind]
        current_effects.append(ChesterTrapBurst(self.pos,self.kind_hint))
        if kind==1:
            add_popup(self.pos,'둔화 장판!',(126,212,255))
            current_new_shots.append(ChesterField(self.owner,self.pos,self.scale,0.,3.,60.,'slow'));return
        for f in fighters+active_bears:
            if f.alive and f.team!=self.team and area_contains(self.pos,60,f.pos,f.radius):
                if kind==0:
                    if f.hurt(chester_raw(self.owner,2400.,self.scale),self.owner)>0 and f.alive and not cc_immune63(f) and getattr(f,'invulnerable_timer',0)<=0:
                        f.pos=move_circle(f.pos,direction(self.pos,f.pos)*30*knockback_scale(f),movement_radius(f),current_obstacles)
                else:apply_fear(f,self.pos)
        if kind==0:
            add_popup(self.pos,'피해!',(255,167,92))
            raw=chester_raw(self.owner,2400.,self.scale)
            for o in active_objectives:
                if objective_area_contains(self.pos,60,o):area_objective(self.owner,o,raw)
            damage_devices_area(self.owner,self.pos,60,raw)
        else:add_popup(self.pos,'공포!',(219,151,255))
    def draw(self):
        viewer=next((f for f in active_fighters if f.human),None);friendly=viewer is not None and viewer.team==self.team
        if self.hidden() and not friendly:return
        h=math.sin(math.pi*(1-self.flight))*45 if self.flight>0 else math.sin(math.pi*self.jump/.5)*28 if self.jump>=0 else 0
        x,y=self.pos-pygame.Vector2(0,h);r=pygame.Rect(round(x)-12,round(y)-12,24,24)
        smooth_draw132.rect(screen,(65,34,87),r,border_radius=4);smooth_draw132.rect(screen,(181,77,190),r.inflate(-4,-4),border_radius=3)
        smooth_draw132.line(screen,(255,230,112),(x-9,y),(x+9,y),4);smooth_draw132.line(screen,(255,230,112),(x,y-9),(x,y+9),4)
        if self.hidden() and friendly and not self.fake:
            pulse=2+math.sin(pygame.time.get_ticks()*.012)*2
            smooth_draw132.circle(screen,(255,194,102),(x,y),14+pulse,2)
        if self.jump>=0:
            smooth_draw132.circle(screen,(255,170,88),(x,y+10),18+math.sin((.5-self.jump)*9)*4,2)
        if friendly:draw_text('가짜' if self.fake else '진짜',x,y-27,WHITE,SMALL,True)
        if self.flight<=0:draw_health_bar(x,y-18,self.hp,self.max_hp,30)

def chester_trap_pair(owner,target,obstacles):
    d=direction(owner.pos,target);reach=min(150.,max(36.,owner.pos.distance_to(pygame.Vector2(target))))
    # Search both sides and inward distances without violating equal range or angle.
    distances=[reach]+[r for r in range(round(reach)-3,35,-3)]+[r for r in range(round(reach)+3,151,3)]
    angles=list(range(20,41));random.shuffle(angles);signs=[-1,1];random.shuffle(signs)
    for length in distances:
        a=owner.pos+d*length
        if not valid_position(a,12,obstacles):continue
        for sign in signs:
            for angle in angles:
                b=owner.pos+d.rotate(sign*angle)*length
                if a.distance_squared_to(b)>=24**2 and valid_position(b,12,obstacles):return a,b
    return None

@lru_cache(maxsize=1)
def chester_mint_art():
    s=pygame.Surface((42,42),pygame.SRCALPHA);c=(21,21)
    draw134.circle(s,(107,247,176,80),c,20);draw134.circle(s,(37,124,106),c,16)
    draw134.circle(s,(118,236,172),c,13)
    draw134.rect(s,(255,255,237),(17,10,8,22),border_radius=2)
    draw134.rect(s,(255,255,237),(10,17,22,8),border_radius=2)
    return s

class ChesterMintEffect(Effect):
    def __init__(self,owner):
        super().__init__(owner.pos,90,(118,236,172),1.5,2);self.owner=owner
    def update(self,dt):
        self.pos=self.owner.pos.copy();return self.owner.alive and super().update(dt)
    def draw(self):
        u=clamp(1-self.life/self.max_life,0,1);img=chester_mint_fade(min(15,round(u*15)))
        screen.blit(img,img.get_rect(center=self.pos+pygame.Vector2(0,-55-38*u)))

@lru_cache(maxsize=16)
def chester_mint_fade(frame):
    s=chester_mint_art().copy();s.set_alpha(round(255*(1-frame/16)));return s

class Chester(Fighter):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs);self.chester_stack=1;self.chester_super=chester_roll();self.chester_buff=None;self.chester_buff_time=0.;self.chester_heal_tick=0.;self.chester_mint=0;self.chester_mint_tick=0.
    def _attack74(self,target,shots,fighters,bears):
        if not normal_attack_ready(self) or blocked63(self):return
        stack=self.chester_stack;enhanced=hyper_on(self);bonus=None;factor=1.
        if stack==1 and self.star==0 and not is_shadow(self):
            kind=0 if enhanced else self.chester_super
            if kind==0:factor=1.5
            elif kind in (1,3):bonus='slow'
            elif kind==2:bonus='poison'
            else:bonus='heal'
        scale=chester_snapshot(self);damage=self.damage*factor*(.65 if enhanced else 1.)
        self.ammo-=1;self.attack_cooldown=.25;self.heal_delay=3.;self.reveal=1.5;animate(self,target)
        heading=direction(self.pos,target)
        for angle in chester_angles(stack,enhanced):shots.append(ChesterProjectile(self,heading.rotate(angle),'bell',damage,scale,bonus,CHESTER_CHARGE*.3 if stack==4 and self.star==1 and not is_shadow(self) else 0.))
        self.chester_stack=stack%4+1
    def _super74(self,target,shots,fighters,bears):
        if blocked63(self) or is_shadow(self) or self.super_charge<100:return
        kind=chester_kind(self);self.super_charge=0.;self.heal_delay=3.;self.reveal=1.5;animate(self,target,True);scale=chester_snapshot(self)
        if kind in (0,5):shots.append(ChesterBomb(self,target,kind==5))
        elif kind==1:shots.append(ChesterProjectile(self,direction(self.pos,target),'jaw',400.,scale))
        elif kind==2:shots.append(ChesterPoisonFan(self,direction(self.pos,target),scale,False))
        elif kind==3:shots.append(ChesterField(self,self.pos,scale))
        else:
            self.chester_mint=3;self.chester_mint_tick=1.
            current_effects.append(ChesterMintEffect(self))
        self.chester_super=chester_roll(self.chester_super)
        if self.star==1:self.chester_stack=4
    def _gadget74(self,target,bears,fighters=None):
        if blocked63(self) or is_shadow(self) or self.gadget_cd>0:return
        if self.gadget_choice==0:
            pair=chester_trap_pair(self,target,current_obstacles)
            if pair is None:add_popup(self.pos,'설치 공간 부족',YELLOW);return
            for d in current_totems:
                if isinstance(d,ChesterTrap) and d.owner is self:d.alive=False
            current_totems.extend((ChesterTrap(self,pair[0]),ChesterTrap(self,pair[1],True)))
        else:
            self.chester_buff=random.randrange(4);self.chester_buff_time=5.;self.chester_heal_tick=1.
            add_popup(self.pos,('이동속도 +150','피해량 +20%','재장전 +150%','초당 HP +420')[self.chester_buff],(255,219,98))
        self.gadget_cd=gadget_cooldown(self)
    def _update74(self,dt,shots=None):
        super()._update74(dt,shots)
        if not self.alive:return
        if self.chester_buff_time>0:
            elapsed=min(dt,self.chester_buff_time);self.chester_buff_time=max(0.,self.chester_buff_time-dt)
            if self.chester_buff==3:
                self.chester_heal_tick-=elapsed
                while self.chester_heal_tick<=1e-8:self.chester_heal_tick+=1.;heal_fighter(self,420.,source=self)
            if self.chester_buff_time<=1e-8:self.chester_buff=None
        if self.chester_mint:
            self.chester_mint_tick-=dt
            while self.chester_mint and self.chester_mint_tick<=1e-8:
                self.chester_mint_tick+=1.;self.chester_mint-=1;heal_fighter(self,1600.,source=self)
    def _draw74(self):
        super()._draw74()
        if self.alive:
            for i in range(self.chester_stack):smooth_draw132.circle(screen,YELLOW,(self.pos.x+(i-(self.chester_stack-1)/2)*9,self.pos.y+24),3)
            if self.chester_buff is not None:smooth_draw132.circle(screen,((100,225,255),(255,119,96),(255,215,70),(100,240,135))[self.chester_buff],self.pos,self.radius+9,2)

def reset_chester(f,reroll=True):
    if f.name!='체스터':return
    f.chester_stack=1
    if reroll:f.chester_super=chester_roll(getattr(f,'chester_super',None))
    f.chester_buff=None;f.chester_buff_time=0.;f.chester_heal_tick=0.;f.chester_mint=0;f.chester_mint_tick=0.

def ai_chester(bot,fighters,bears,dt,obstacles,shots):
    if blocked63(bot):return
    enemy=get_target(bot,fighters,bears);kind=chester_kind(bot)
    if bot.super_charge>=100:
        if kind==4 and bot.hp<=bot.max_hp-2400:bot.use_super(bot.pos,shots,fighters,bears)
        elif enemy is not None:
            dist=bot.pos.distance_to(enemy.pos);clear=not wall_blocks(bot.pos,enemy.pos,obstacles)
            if (kind in (0,5) and dist<=189.9+50) or (kind==1 and clear and dist<=260.1) or (kind==2 and clear and dist<=170.1) or (kind==3 and dist<=90):bot.use_super(auto_aim_point120(bot,enemy,True) if kind in (0,5) else enemy.pos,shots,fighters,bears)
    if active_mode in SHOWDOWN_MODES and bot.hp>bot.max_hp*.55 and (enemy is None or bot.pos.distance_squared_to(enemy.pos)>bot.attack_range**2):
        cube=min((c for c in active_cubes if c.alive),key=lambda c:bot.pos.distance_squared_to(c.pos),default=None)
        if cube is not None and bot.pos.distance_squared_to(cube.pos)<300**2:bot_move_toward(bot,cube.pos,dt,obstacles);return
        box=min((o for o in active_objectives if o.get('hp',0)>0 and o.get('team')==-1),key=lambda o:bot.pos.distance_squared_to(o['pos']),default=None)
        if box is not None and bot.pos.distance_squared_to(box['pos'])<270**2:
            if normal_attack_ready(bot) and bot.pos.distance_to(box['pos'])<=bot.attack_range+box['r'] and not wall_blocks(bot.pos,box['pos'],obstacles):bot.attack(box['pos'],shots,fighters,bears)
            else:bot_move_toward(bot,box['pos'],dt,obstacles)
            return
    if active_mode=='핫존' and active_objectives and bot.hp>bot.max_hp*.4 and (enemy is None or bot.pos.distance_squared_to(enemy.pos)>bot.attack_range**2):
        zone=min(active_objectives,key=lambda o:bot.pos.distance_squared_to(o['pos']))
        if bot.pos.distance_to(zone['pos'])>zone['r']:bot_move_toward(bot,zone['pos'],dt,obstacles);return
    if enemy is None:search_for_enemy(bot,dt,obstacles);return
    dist=bot.pos.distance_to(enemy.pos)
    if bot.gadget_cd<=0 and (bot.gadget_choice==0 and dist<=180 or bot.gadget_choice==1 and dist<=249.9):bot.use_gadget(enemy.pos,bears,fighters)
    if dist<=bot.attack_range+enemy.radius and not wall_blocks(bot.pos,enemy.pos,obstacles) and normal_attack_ready(bot):bot.attack(lead68(bot,enemy),shots,fighters,bears)
    if dist>bot.attack_range*(.65 if bot.chester_stack>=3 else .85) or wall_blocks(bot.pos,enemy.pos,obstacles):bot_move_toward(bot,enemy.pos,dt,obstacles)

def tick_candy_status(fighters,bears,shots,dt):
    fields=[s for s in shots if isinstance(s,ChesterField) and s.life>0]
    for f in fighters+bears:
        if not f.alive:clear_candy_status(f);continue
        f.fixed_slow_left=max(0.,getattr(f,'fixed_slow_left',0.)-dt)
        immune=getattr(f,'respawn_protection',0)>0 or poco_immune(f) or getattr(f,'edgar_cc',0)>0
        f.candy_field_slow=not immune and any(s.team!=f.team and area_contains(s.pos,s.radius,f.pos,f.radius) for s in fields)
        if immune:clear_candy_status(f)

def draw_fear_badge(f):
    if not fear_active(f):return
    p=f.pos+pygame.Vector2(0,-55-getattr(f,'jump_height',0));draw_fear_ghost(screen,p,11)

def draw_fear_ghost(surface,p,r):
    x,y=p;draw134.circle(surface,(197,129,247),(x,y),r);draw134.polygon(surface,(197,129,247),[(x-r,y),(x-r,y+r),(x-r/2,y+r/2),(x,y+r),(x+r/2,y+r/2),(x+r,y+r),(x+r,y)])
    for k in (-1,1):draw134.ellipse(surface,(50,20,67),(x+k*r*.4-r*.17,y-r*.35,r*.34,r*.55))
    draw134.ellipse(surface,(50,20,67),(x-r*.2,y+r*.12,r*.4,r*.45))

@lru_cache(maxsize=1)
@cache_render_asset134
def fear_overlay():
    s=pygame.Surface((WIDTH,HEIGHT),pygame.SRCALPHA)
    for i in range(0,80,4):draw134.rect(s,(36,5,57,max(8,105-i)),(i,i,WIDTH-2*i,HEIGHT-2*i),4,border_radius=14)
    draw_fear_ghost(s,(95,120),35);draw_fear_ghost(s,(WIDTH-95,120),35)
    return s

def draw_fear_screen(f):
    if not fear_active(f):return
    screen.blit(fear_overlay(),(0,0));draw_text(f'공포!  {f.fear_left:.1f}초',WIDTH//2,83,(236,190,255),BIG,True)

# Registration keeps the same profile, pick/ban, gear and shadow factories.
ROLES['체스터']='대미지 딜러'
GADGETS['체스터']=[('광대의 서프라이즈','5타일 상자 설치, HP 3600. 적 2타일 감지 후 폭발: 2400 피해 및 1타일 넉백 / 공포 2초 / 둔화 장판 3초.'),('젤리 빈','5초간 무작위 강화: 이동 +150 / 피해 +20% / 재장전 +150% / 초당 420 회복.')]
STAR_NAMES['체스터']=('강력한 한 방울','광대의 특권')
STAR_DESCRIPTIONS['체스터']=('1스택만 강화: 캔디 팝 2010 피해, 왕사탕/팝핑 속도 350 제한 1.5초, 살미아키 560×2 독, 박하 피해량 50% 회복.','4스택 명중 시 궁극기 충전량 +30%, 하이퍼차지 충전은 기존대로.')
BUFFIES['체스터']=('같은 거리, 좌우 20~40도 가짜 상자 추가 및 즉시 은신','브롤러 처치 시 가젯 50% 충전','하이퍼차지 중 1스택은 캔디 팝 강화 적용','궁극기 사용 직후 4스택으로 변경')
PASSIVE_INFO['체스터']=('무작위','1→2→3→4 방울 순환. 사망 시 1스택. 궁극기 5종 무작위, 본인만 미리 확인.','그림자는 1~4 방울 순환을 계승하며 궁극기·가젯·스타파워·하차는 없음.')

# ===== src/brawlers/spark.py (12.4) =====
SPARK_SPEED=330.
SPARK_PAUSE=2.
SPARK_BONUS_RANGE=60.
SPARK_SUPER_RADIUS=75.
SPARK_SUPER_DAMAGE=3000.
SPARK_ROOT_TIME=1.5
DOUG_TAP_MS=220

SPARK_RADIUS=9.
SPARK_TRAIL_DURATION=3.
SPARK_TRAIL_DAMAGE=200.
SPARK_TRAIL_RADIUS=9.
SPARK_TRAIL_INTERVAL=1.

def spark_initial_range(f):
    return f.attack_range+(90. if hyper_on(f) and not is_shadow(f) else 0.)

def reset_spark_state(f):
    f.spark_armed=False;f.spark_speed_left=0.
    f.spark_root_left=0.;f.spark_stun_left=0.;f.spark_slow_left=0.
    f.spark_trail_slow=False;f.spark_trail_elapsed=0.;f.spark_delayed=[]

def clear_spark_debuffs(f):
    if getattr(f,'spark_root_left',0)>0 and getattr(f,'root_timer',0)<=f.spark_root_left+1e-6:f.root_timer=0.
    if getattr(f,'spark_stun_left',0)>0 and getattr(f,'stun_timer',0)<=f.spark_stun_left+1e-6:f.stun_timer=0.
    f.spark_root_left=0.;f.spark_stun_left=0.;f.spark_slow_left=0.
    f.spark_trail_slow=False;f.spark_delayed=[]
    if not f.alive:f.spark_trail_elapsed=0.

def spark_cc_allowed(f):
    return f.alive and not cc_immune63(f) and not any(getattr(f,k,0)>0 for k in ('invulnerable_timer','bear_invulnerable','respawn_protection','jump_timer','lift_timer')) and not getattr(f,'jump_landing_pending',False)

def spark_cancel_motion(f):
    # Root does not suppress stationary attacks. Stop outstanding ground mobility.
    for k in ('dash_timer','dash_damage','mortis_left','mina_dash_left','nova_dash_left'):
        if hasattr(f,k):setattr(f,k,0.)
    if getattr(f,'pve_robot',False) and getattr(f,'pattern',None) in ('charge','dashing'):
        f.pattern=None;f.dash_remaining=0.

def spark_bind(f,stun=False):
    if not spark_cc_allowed(f):return False
    t=min(SPARK_ROOT_TIME,BIG_STUN_CAP) if getattr(f,'big_brawler',False) else SPARK_ROOT_TIME
    if stun:
        f.spark_stun_left=max(getattr(f,'spark_stun_left',0.),t)
        f.stun_timer=max(getattr(f,'stun_timer',0.),t)
    else:
        f.spark_root_left=max(getattr(f,'spark_root_left',0.),t)
        f.root_timer=max(getattr(f,'root_timer',0.),t)
    spark_cancel_motion(f)
    if stun and isinstance(f,Fighter):cancel_for_float(f)
    return True

def spark_slow(f,seconds):
    if spark_cc_allowed(f):f.spark_slow_left=max(getattr(f,'spark_slow_left',0.),seconds)

def spark_area_damage(owner,pos,radius,damage,fighters,bears):
    for e in dict.fromkeys(fighters+bears):
        if e.alive and e.team!=owner.team and area_contains(pos,radius,e.pos,e.radius):e.hurt(damage,owner)
    for o in active_objectives:
        if objective_area_contains(pos,radius,o):area_objective(owner,o,damage)
    damage_devices_area(owner,pos,radius,damage)

class SparkTrail:
    """A single trail per enhanced shot. Each swept segment expires independently."""
    radius=SPARK_TRAIL_RADIUS
    def __init__(self,orb):
        self.orb=orb;self.owner=orb.owner;self.team=orb.team;self.pos=orb.pos.copy()
        self.segments=deque();self.clock=0.;self.life=SPARK_TRAIL_DURATION
        self.damage=SPARK_TRAIL_DAMAGE*hyper_damage(self.owner)
    def add_segment(self,a,b):
        if a.distance_squared_to(b)>1e-10:
            self.segments.append((a.copy(),b.copy(),self.clock+SPARK_TRAIL_DURATION));self.pos=b.copy()
    def touches(self,f):
        reach=self.radius+f.radius
        for a,b,expiry in self.segments:
            if expiry<=self.clock:continue
            if not (min(a.x,b.x)-reach<=f.pos.x<=max(a.x,b.x)+reach and min(a.y,b.y)-reach<=f.pos.y<=max(a.y,b.y)+reach):continue
            if segment_dist(f.pos,a,b)<=reach:return True
        return False
    def update(self,dt,obstacles,fighters,bears):
        self.clock+=dt
        while self.segments and self.segments[0][2]<=self.clock+1e-9:self.segments.popleft()
        self.life=max(0.,self.segments[-1][2]-self.clock) if self.segments else 0.
        return bool(self.segments) or not self.orb.spent
    def draw(self):
        clip=screen.get_clip().inflate(24,24)
        for i,(a,b,expiry) in enumerate(self.segments):
            if not clip.clipline(a,b):continue
            fade=max(1,math.ceil(clamp((expiry-self.clock)/.4,0,1)*7))
            if a.distance_squared_to(b)<=16:
                image=spark_trail_art(fade,(int(self.clock*16)+i)%4,self.orb.purple)
                q=(a+b)*.5;screen.blit(image,image.get_rect(center=(round(q.x),round(q.y))))
            else:
                smooth_draw132.line(screen,(167,99,242) if self.orb.purple else (54,181,227),a,b,18)

@lru_cache(maxsize=56)
@cache_render_asset134
def spark_trail_art(fade,phase,purple):
    surf=pygame.Surface((24,24),pygame.SRCALPHA);p=(12,12);alpha=fade/7
    base=(177,90,255) if purple else (43,185,250)
    draw134.circle(surf,(*base,round(65*alpha)),p,11)
    draw134.circle(surf,(*base,round(120*alpha)),p,9)
    draw134.lines(surf,(207,244,255,round(210*alpha)),False,[(7,15),(10,8+phase),(13,15-phase),(17,8)],1)
    return surf

def tick_spark_status(fighters,bears,shots,dt):
    trails=[s for s in shots if isinstance(s,SparkTrail) and s.segments]
    for f in dict.fromkeys(fighters+bears):
        if not f.alive:
            clear_spark_debuffs(f);continue
        f.spark_speed_left=max(0.,getattr(f,'spark_speed_left',0.)-dt)
        if poco_immune(f) or getattr(f,'edgar_cc',0)>0 or getattr(f,'respawn_protection',0)>0:
            clear_spark_debuffs(f)
        previous_stun=getattr(f,'spark_stun_left',0.)
        for k in ('spark_root_left','spark_stun_left','spark_slow_left'):
            setattr(f,k,max(0.,getattr(f,k,0.)-dt))
        if previous_stun>0 and f.spark_stun_left<=0 and not isinstance(f,Fighter) and getattr(f,'stun_timer',0)<=SPARK_ROOT_TIME:f.stun_timer=0.
        if f.spark_root_left>0:spark_cancel_motion(f)
        # Repeated contacts never stack; damage ticks once per second of continuous exposure.
        trail=next((t for t in trails if t.team!=f.team and t.touches(f)),None)
        f.spark_trail_slow=trail is not None and spark_cc_allowed(f)
        if trail is not None and not getattr(f,'respawn_protection',0)>0:
            f.spark_trail_elapsed=getattr(f,'spark_trail_elapsed',0.)+dt
            while f.spark_trail_elapsed>=SPARK_TRAIL_INTERVAL-1e-9 and f.alive:
                f.spark_trail_elapsed-=SPARK_TRAIL_INTERVAL;f.hurt(trail.damage,trail.owner)
        else:f.spark_trail_elapsed=0.
        if not f.alive:continue
        pending=getattr(f,'spark_delayed',[]);f.spark_delayed=[]
        for left,owner,damage in pending:
            if not f.alive:break
            if left>dt+1e-9:f.spark_delayed.append((left-dt,owner,damage))
            else:
                f.hurt(damage,owner)
                if len(current_effects)<160:current_effects.append(SparkBurst(f.pos,False,18.))

@lru_cache(maxsize=24)
@cache_render_asset134
def spark_status_art(frame,purple):
    surf=pygame.Surface((88,88),pygame.SRCALPHA);p=pygame.Vector2(44,44)
    rng=random.Random(770+frame);base=(177,90,255) if purple else (43,185,250)
    for i in range(7):
        a=i*math.tau/7+frame*.16;v=pygame.Vector2(math.cos(a),math.sin(a));side=v.rotate(90)
        pts=[p+v*18+side*3,p+v*rng.uniform(23,32)-side*6,p+v*rng.uniform(28,40)+side*4]
        draw134.lines(surf,(*base,175),False,pts,5);draw134.lines(surf,(224,248,255,240),False,pts,1)
    return surf

def draw_spark_status(f):
    if not f.alive:return
    p=f.pos-pygame.Vector2(0,getattr(f,'jump_height',0))
    purple=getattr(f,'spark_stun_left',0)>0
    if purple or getattr(f,'spark_root_left',0)>0:
        image=spark_status_art(pygame.time.get_ticks()//60%12,purple)
        screen.blit(image,image.get_rect(center=(round(p.x),round(p.y-13))))
    if getattr(f,'spark_armed',False):
        q=p-pygame.Vector2(0,86)
        smooth_draw132.circle(screen,(32,72,53),q,10,4)
        smooth_draw132.circle(screen,(104,255,139),q,8,3)
    if getattr(f,'spark_speed_left',0)>0:
        smooth_draw132.ellipse(screen,(115,232,255),(p.x-24,p.y+4,48,12),2)

def spark_live_orb(owner,shots):
    """A single live orb per actor; trail/marks and other actors' orbs do not count."""
    return next((s for s in reversed(shots) if isinstance(s,SparkOrb) and s.owner is owner
                 and not s.spent and s.life>1e-9 and (not s.held or s.pause_left>1e-9)),None)

def spark_held(owner,shots):
    orb=spark_live_orb(owner,shots)
    return orb if orb is not None and orb.held else None

def spark_stop(owner,shots):
    if blocked63(owner):return False
    orb=spark_live_orb(owner,shots)
    return orb.freeze() if orb is not None else False

def spark_redirect(owner,shots,target):
    if blocked63(owner):return False
    orb=spark_held(owner,shots)
    return orb.redirect(target) if orb is not None else False

@lru_cache(maxsize=192)
@cache_render_asset134
def spark_orb_art(frame,fade,purple,armed=False):
    # Finite palette/frame cache; local RNG never affects gameplay randomness.
    size=64;surf=pygame.Surface((size,size),pygame.SRCALPHA);p=pygame.Vector2(32,32)
    base=(173,78,255) if purple else (42,184,255);light=(239,193,255) if purple else (162,241,255)
    for r,alpha in ((23,22),(19,38),(15,65),(11,125),(9,220)):
        draw134.circle(surf,(*base,round(alpha*fade/7)),p,r)
    rng=random.Random(frame+735)
    for i in range(7):
        angle=i*360/7+frame*19;v=pygame.Vector2(1,0).rotate(angle);side=v.rotate(90)
        pts=[p+v*4,p+v*10+side*rng.uniform(-5,5),p+v*15+side*rng.uniform(-5,5),p+v*rng.uniform(19,26)]
        draw134.lines(surf,(*base,round(200*fade/7)),False,pts,4)
        draw134.lines(surf,(*light,round(255*fade/7)),False,pts,1)
    draw134.circle(surf,(*light,round(245*fade/7)),p,9)
    if armed:draw134.circle(surf,(255,218,79,round(245*fade/7)),p,13,2)
    draw134.circle(surf,(255,255,255,round(255*fade/7)),p,4)
    return surf

class SparkBurst(Effect):
    def __init__(self,pos,purple,radius=SPARK_SUPER_RADIUS):
        super().__init__(pos,radius,(188,98,255) if purple else (80,217,255),.48,4)
        self.purple=purple
    def draw(self):
        progress=clamp(1-self.life/self.max_life,0,1);r=self.radius*(.24+.76*min(1.,progress*2.5))
        smooth_draw132.circle(screen,self.color,self.pos,round(r),3)
        for i in range(12):
            v=pygame.Vector2(1,0).rotate(i*30+progress*32);side=v.rotate(90)
            pts=[self.pos+v*r*.2,self.pos+v*r*.47+side*r*.12,self.pos+v*r*.64-side*r*.1,self.pos+v*r]
            smooth_draw132.lines(screen,self.color,False,pts,3)
            smooth_draw132.lines(screen,(226,250,255),False,pts,1)

class SparkOrb(Projectile):
    def __init__(self,owner,angle,damage,reach):
        super().__init__(owner,owner.pos,angle,SPARK_SPEED,damage,(81,211,241),SPARK_RADIUS,max_range=reach)
        self.initial_range=reach;self.held=False;self.redirected=False;self.spent=False;self.pause_left=0.;self.purple=hyper_on(owner) and not is_shadow(owner);self.age=0.
        self.turns=0;self.max_turns=3 if self.purple else 1;self.stop_marks=[]
        self.star=-1 if is_shadow(owner) else owner.star
        self.armed=not is_shadow(owner) and getattr(owner,'spark_armed',False)
        self.trail=SparkTrail(self) if self.armed else None
        self.extra_damage_scale=hyper_damage(owner)
    def freeze(self):
        # Hyper buff allows a final stationary detonation after three redirects, not a fourth redirect.
        if self.held or self.spent or self.life<=1e-9:return False
        if self.turns>=self.max_turns and not (self.purple and self.owner.super_charge>=100 and not is_shadow(self.owner)):return False
        self.held=True;self.pause_left=SPARK_PAUSE;self.vel.update(0,0);return True
    def burst_centers(self):return (*self.stop_marks,self.pos) if self.purple else (self.pos,)
    def redirect_range(self):return max(0.,self.life*SPARK_SPEED)+SPARK_BONUS_RANGE+(30. if self.star==0 else 0.)
    def redirect(self,target,fighters=None,bears=None):
        if not self.held or self.spent or self.turns>=self.max_turns or self.pause_left<=1e-9 or self.pos.distance_squared_to(target)<=1e-12:return False
        if self.purple:self.stop_marks.append(self.pos.copy())
        self.life=self.redirect_range()/SPARK_SPEED;self.vel=direction(self.pos,target)*SPARK_SPEED
        self.held=False;self.turns+=1;self.redirected=True;self.pause_left=0.
        if self.star==0:
            spark_area_damage(self.owner,self.pos,30.,500.*self.extra_damage_scale,active_fighters if fighters is None else fighters,active_bears if bears is None else bears)
            if len(current_effects)<160:current_effects.append(SparkBurst(self.pos,self.purple,30.))
        return True
    def on_actor_hit(self,target):
        if self.armed:spark_bind(target)
        if self.star==1 and target.alive:
            spark_slow(target,.5)
            if not hasattr(target,'spark_delayed'):target.spark_delayed=[]
            target.spark_delayed.append((1.,self.owner,200.*self.extra_damage_scale))
    def update(self,dt,obstacles,fighters,bears):
        if self.spent:return False
        self.age+=dt
        if self.held:
            self.pause_left=max(0.,self.pause_left-dt)
            if self.pause_left<=1e-9:self.spent=True;self.stop_marks.clear();return False
            return True
        owner=self.owner
        if not owner.human and owner.alive and (self.turns<self.max_turns or (self.purple and owner.super_charge>=100)) and not blocked63(owner):
            if spark_held(owner,current_new_shots) is None:
                enemies=[e for e in fighters+bears if e.alive and e.team!=self.team and visible_to(owner,e) and not getattr(e,'invulnerable_timer',0)]
                if enemies:
                    target=min(enemies,key=lambda e:self.pos.distance_squared_to(e.pos));d=self.pos.distance_to(target.pos)
                    if not is_shadow(owner) and owner.super_charge>=100 and any(area_contains(p,SPARK_SUPER_RADIUS,e.pos,e.radius) for p in self.burst_centers() for e in enemies):
                        if self.freeze():owner.use_super(self.pos,current_new_shots,fighters,bears);return not self.spent
                    if self.turns<self.max_turns and self.age>.12 and d>target.radius+self.radius and d<=self.redirect_range() and not wall_blocks(self.pos,target.pos,obstacles):
                        ahead=self.pos+self.vel*min(.18,self.life);aim=direction(self.pos,target.pos)
                        if aim.dot(self.vel.normalize())<.70 or first_wall_hit(self.pos,ahead,self.radius,obstacles)[0] is not None:
                            if self.freeze():self.redirect(target.pos,fighters,bears)
        start=self.pos.copy();result=super().update(dt,obstacles,fighters,bears)
        if self.trail is not None:self.trail.add_segment(start,self.pos)
        if not result:
            self.spent=True;self.stop_marks.clear();add_effect(self.pos,18,(100,220,255),.18,2)
        return result
    def draw(self):
        if self.spent:return
        frame=int(self.age*18)%12
        if self.stop_marks:
            mark=spark_orb_art(frame,3,True,False)
            for p in self.stop_marks:screen.blit(mark,mark.get_rect(center=(round(p.x),round(p.y))))
        fade=7 if not self.held else max(0,min(7,math.ceil(self.pause_left/SPARK_PAUSE*7)))
        img=spark_orb_art(frame,fade,self.purple,self.armed)
        if not self.held:CombatVisuals.projectile(self)
        screen.blit(img,img.get_rect(center=(round(self.pos.x),round(self.pos.y))))

def spark_chain_burst(owner,centers,damage,enhanced,fighters,bears):
    targets=[]
    for e in dict.fromkeys(fighters+bears):
        if not e.alive or e.team==owner.team:continue
        origin=min(centers,key=lambda p:p.distance_squared_to(e.pos))
        if area_contains(origin,SPARK_SUPER_RADIUS,e.pos,e.radius):targets.append((e,origin))
    for e,origin in targets:
        if e.hurt(damage,owner)>0:
            owner.charge_super(18.)
            if spark_bind(e,enhanced) and enhanced:push_enemy(owner,e,origin,30.)
    for o in active_objectives:
        if 'hp' in o and any(objective_area_contains(p,SPARK_SUPER_RADIUS,o) for p in centers):area_objective(owner,o,damage)
    seen=set()
    for p in centers:
        damage_devices_area(owner,p,SPARK_SUPER_RADIUS,damage,seen=seen)
        if len(current_effects)<160:current_effects.append(SparkBurst(p,enhanced))

class Spark(Fighter):
    def _attack74(self,target,shots,fighters,bears):
        if blocked63(self) or not normal_attack_ready(self) or spark_live_orb(self,shots) is not None:return
        prepared=self._prepare_attack(target)
        if prepared is None:return
        d,angle=prepared;self.ammo-=1;self.attack_cooldown=.28;self.reveal=1.5
        animate(self,target)
        orb=SparkOrb(self,angle,self.damage*hyper_damage(self),spark_initial_range(self));shots.append(orb)
        self.spark_armed=False
        if orb.trail is not None:shots.append(orb.trail)
    def _super74(self,target,shots,fighters,bears):
        if blocked63(self) or is_shadow(self) or self.super_charge<100:return
        orb=spark_held(self,shots)
        if orb is None or self._prepare_super(orb.pos) is None:return
        centers=tuple(p.copy() for p in orb.burst_centers())
        orb.spent=True;orb.held=False;orb.stop_marks.clear();self.reveal=1.5;animate(self,orb.pos,True)
        enhanced=hyper_on(self);damage=SPARK_SUPER_DAMAGE*hyper_damage(self)
        spark_chain_burst(self,centers,damage,enhanced,fighters,bears)
    def _gadget74(self,target,bears,fighters=None):
        if blocked63(self) or is_shadow(self) or self.gadget_cd>0:return
        if self.gadget_choice==0:
            if getattr(self,'spark_armed',False):return
            self.spark_armed=True
        else:
            for e in dict.fromkeys((fighters or [])+bears):
                if e.team!=self.team and area_contains(self.pos,60.,e.pos,e.radius):spark_bind(e)
            self.spark_speed_left=3.
            if len(current_effects)<160:current_effects.append(SparkBurst(self.pos,False,60.))
        self.gadget_cd=gadget_cooldown(self)

ROLES['스파크']='저격수'
GADGETS['스파크']=[('고압 전류','다음 일반 공격 명중 시 1.5초 속박 (20초)'),('전기 방출','자신 주변 2타일의 적을 1.5초 속박 (20초)')]
STAR_NAMES['스파크']=('전류 증폭','감전')
STAR_DESCRIPTIONS['스파크']=('탄환 방향 전환마다 추가 사거리 +1타일.','일반 공격 명중 시 0.5초간 이동 속도 20% 감소.')
BUFFIES['스파크']=('탄환 경로에 3초간 잔류 전류: 초당 200 피해, 20% 감속','3초 동안 자신의 이동 속도 +20%','방향 전환 지점 반경 1타일에 500 피해','일반 공격 명중 1초 뒤 200 추가 피해')
PASSIVE_INFO['스파크']=('전기 탄환 제어','설정한 SPACE/좌클릭으로 정지. 2초 내 좌클릭 조준 후 놓아 방향 전환(1회, 하차 3회). 남은 사거리 +2타일. 필드에 탄환 1개만 유지.','정지탄에서 궁극기 발동. 하차탄은 이전 정지 지점에서도 폭발. 그림자는 일반 공격만 계승.')

# ===== src/brawlers/surge_damian.py =====
# All world distances are pixels; one tile = 30. Buffies are automatic,
# consistent with the equipment system in earlier versions.
SURGE_RANGES=(200.1,200.1,260.1,260.1)
SURGE_SPLIT_ANGLES=(-120,-90,-60,60,90,120)
DAMIAN_RING_R=150.
DAMIAN_SPEAKER_RADIUS=50.

def reset_127(f):
    if f.name=='서지':
        f.surge_stage=0;f.surge_power=0.;f.surge_shield=0.;f.surge_fast=0.;f.surge_follow=None
        f.attack_range=SURGE_RANGES[0];f.speed=117.5*.6
        if getattr(f,'star',-1)==1 and not is_shadow(f):f.super_charge=100.
    elif f.name=='데미안':
        f.damian_hits=0;f.damian_ready=0.;f.damian_fast=0.;f.damian_generation=getattr(f,'damian_generation',0)+1
        f.damian_cast=getattr(f,'damian_cast',0)+1;f.damian_marks={};f.damian_punch_side129=-1

def jump127(f,target,reach,duration):
    end=nearby_landing(f,target,reach,current_obstacles)
    if end is None:
        desired=bounded_point(aimed_point(f,target,reach),movement_radius(f)+1)
        end=recover_actor_position(desired,movement_radius(f),current_obstacles)
        if not valid_position(end,movement_radius(f),current_obstacles):end=f.pos.copy()
    f.jump_start=f.pos.copy();f.jump_end=pygame.Vector2(end);f.jump_duration=f.jump_timer=duration
    f.jump_landing_pending=False;f.jump_trail_timer=0.;f.super_charge=0.;f.heal_delay=3.;f.reveal=1.5
    f.hyper_jump=hyper_on(f);f.dash_timer=f.knockback_timer=0.;animate(f,target,True)

def push127(target,heading,reach):
    if not target.alive or getattr(target,'invulnerable_timer',0)>0 or getattr(target,'bear_invulnerable',0)>0 or getattr(target,'jump_timer',0)>0 or getattr(target,'jump_landing_pending',False) or cc_immune63(target):return False
    if heading.length_squared()<1e-9:heading=pygame.Vector2(1,0)
    target.knockback_vector=heading.normalize();target.knockback_speed=420.;target.knockback_timer=reach/420.;drop_knocked_ball(target);return True

class SurgeBolt(Projectile):
    def __init__(self,owner,pos,heading,damage,charge,reach,stage,kind='main',seen=None,reflect=False,buffy=False):
        speed=350. if kind=='main' else 300.
        super().__init__(owner,pos,math.atan2(heading.y,heading.x),speed,damage,(255,199,67) if kind=='main' else (255,236,141),10.05 if kind=='main' else 6.,reach/speed)
        self.kind127=kind;self.stage127=stage;self.charge127=charge;self.reflect127=reflect;self.buffy127=buffy
        self.shared127=set() if seen is None else seen;self.hit_targets=self.shared127;self.objective_hits=self.shared127
    def split127(self,heading,angles,kind='split'):
        for a in angles:
            current_new_shots.append(SurgeBolt(self.owner,self.pos,heading.rotate(a),self.damage*.5,self.charge127*.5,120.,self.stage127,kind,self.shared127))
    def update(self,dt,obstacles,fighters,bears):
        # A single attack shares its hit set across all descendants. Only the
        # main bolt reflects, and reflection never grants extra travel distance.
        remain=min(dt,self.life)
        while remain>1e-8:
            a=self.pos.copy();b=a+self.vel*remain;heading=self.vel.normalize()
            wt,normal=mina_ray_hit(a,b,self.radius,obstacles)
            barrier=windmill_contact(self,a,b,fighters)
            blocked=barrier is not None and (wt is None or barrier<wt)
            limit=barrier if blocked else wt if wt is not None else 1.
            hits=projectile_contacts(self,a,b,tuple(e for e in (*fighters,*bears) if not getattr(e,'jump_timer',0)>0 and not getattr(e,'jump_landing_pending',False) and not is_floating(e) and not getattr(e,'lift_timer',0)>0),active_objectives,limit,blocked or wt is not None)
            if hits:
                t,kind,target=hits[0];self.pos=a.lerp(b,t)
                if kind==1:projectile_objective_damage(self,target,active_cubes,self.pos)
                else:
                    self.shared127.add(target)
                    if getattr(target,'deflect',0)>0:target.charge_super(5);return False
                    if target.hurt(self.damage,self.owner)>0 and kind==0:normal_charge(self.owner,self.charge127)
                if self.kind127 in ('main','bounce'):
                    self.split127(heading,SURGE_SPLIT_ANGLES if self.stage127>=3 else (-90,90))
                add_effect(self.pos,18,(255,209,87),.18,2);return False
            self.pos=a.lerp(b,limit)
            elapsed=remain*limit;self.life-=elapsed;remain-=elapsed
            if blocked:return False
            if wt is None:return self.life>1e-8
            if not self.reflect127 or self.kind127!='main' or normal is None:return False
            if heading.dot(normal)>=-1e-7:return False
            self.vel=self.vel.reflect(normal);self.pos+=normal*.08
            add_effect(self.pos,13,(255,222,95),.16,2)
            if self.buffy127:self.split127(self.vel.normalize(),(-30,30),'bounce')
            # Consume a tiny positive travel budget even at touching corners.
            cost=min(remain,.08/self.speed_value);remain-=cost;self.life-=cost
            if self.life<=1e-8:return False
        return self.life>1e-8

class Surge(Fighter):
    def _attack74(self,target,shots,fighters,bears):
        if not normal_attack_ready(self) or blocked63(self):return
        heading=direction(self.pos,target);self.ammo-=1;self.attack_cooldown=.4;self.heal_delay=3.;self.reveal=1.5;animate(self,target)
        damage=self.damage*hyper_damage(self);reflect=self.star==0 and not is_shadow(self)
        shots.append(SurgeBolt(self,self.pos,heading,damage,35.4,self.attack_range,self.surge_stage,reflect=reflect,buffy=reflect))
        if hyper_on(self) and not is_shadow(self):self.surge_follow=[.125,heading,damage*.5,self.attack_range,self.surge_stage,reflect]
    def _super74(self,target,shots,fighters,bears):
        if blocked63(self) or is_shadow(self) or self.super_charge<100:return
        if self.star==1 and self.surge_stage>=2:self.surge_fast=2.
        jump127(self,target,159.9 if hyper_on(self) else 80.1,.75)
        self.surge_stage=min(3,self.surge_stage+1);self.attack_range=SURGE_RANGES[self.surge_stage];self.speed=142.5*.6
    def resolve_super_landing(self,fighters,bears):
        if not self.jump_landing_pending:return
        self.jump_landing_pending=False;boost=self.hyper_jump or hyper_on(self);damage=2000*(1.05 if boost else 1)*gear_damage(self)
        add_effect(self.pos,70,(204,128,255) if boost else (255,218,79),.45,5)
        for e in (*fighters,*bears):
            if e.alive and e.team!=self.team and area_contains(self.pos,69.9,e.pos,e.radius):
                if e.hurt(damage,self)>0:self.charge_super(18.725);push127(e,direction(self.pos,e.pos),60.)
        damage_devices_area(self,self.pos,69.9,damage)
        for o in active_objectives:
            if objective_area_contains(self.pos,69.9,o):area_objective(self,o,damage)
        if boost:
            seen=set()
            for a in range(0,360,45):current_new_shots.append(SurgeBolt(self,self.pos,pygame.Vector2(1,0).rotate(a),840.,17.7,120.,self.surge_stage,'landing',seen))
    def _gadget74(self,target,bears,fighters=None):
        if blocked63(self) or is_shadow(self) or self.gadget_cd>0:return
        self.gadget_cd=gadget_cooldown(self)
        if self.gadget_choice==0:self.surge_power=5.
        else:self.surge_shield=2.
    def charge_super(self,amount):
        if self.surge_power>0:amount*=1.3
        return super().charge_super(amount)
    def _update74(self,dt,shots=None):
        super()._update74(dt,shots)
        if not self.alive:return
        for k in ('surge_power','surge_shield','surge_fast'):setattr(self,k,max(0.,getattr(self,k)-dt))
        if self.surge_follow is not None and shots is not None:
            q=self.surge_follow;q[0]-=dt
            if q[0]<=1e-8:
                self.surge_follow=None
                if not blocked63(self):shots.append(SurgeBolt(self,self.pos,q[1],q[2],17.7,q[3],q[4],reflect=q[5],buffy=q[5]))
    def _draw74(self):
        super()._draw74()
        if self.alive:
            x,y=self.pos.x,self.pos.y-self.jump_height
            for i in range(self.surge_stage+1):smooth_draw132.lines(screen,(255,216,63),False,[(x+26,y-36-i*5),(x+30,y-40-i*5),(x+34,y-36-i*5)],2)
            if self.surge_shield>0:smooth_draw132.circle(screen,(101,220,255),(x,y),self.radius+10,3)
            elif self.surge_power>0:smooth_draw132.circle(screen,(125,255,131),(x,y),self.radius+8,2)

@lru_cache(maxsize=80)
@cache_render_asset134
def damian_wave_art129(phase,intensity,burst=False):
    size=176;center=88;s=pygame.Surface((size,size),pygame.SRCALPHA)
    strength=clamp(intensity,0,3);a=phase*math.tau/16
    if burst:
        u=phase/15;outer=80.1*min(1.,.30+u*1.6);alpha=round(230*(1-u))
        for frac,c,w in ((1.,(232,145,255),4),(.83,(255,185,236),3),(.64,(105,222,249),2)):
            draw134.circle(s,(*c,alpha),(center,center),max(1,round(outer*frac)),w)
        if phase<5:draw134.circle(s,(220,135,255,max(0,65-phase*13)),(center,center),80)
    else:
        draw134.circle(s,(156,65,204,16+strength*7),(center,center),80)
        for j,(col,base) in enumerate((((242,126,223),76),((164,110,255),65),((91,216,236),52))):
            pts=[]
            for k in range(64):
                theta=k*math.tau/64
                r=base+(1.5+strength*.7)*math.sin(theta*9+a+j*1.5)
                pts.append((round(center+r*math.cos(theta)),round(center+r*math.sin(theta))))
            draw134.lines(s,(*col,105+strength*39),True,pts,2+(strength>=2))
        draw134.circle(s,(221,155,252,95+strength*36),(center,center),80,1)
    return s

class DamianWaveBurst129(Effect):
    def __init__(self,pos):super().__init__(pos,80.1,(215,128,245),.35,3)
    def draw(self):
        phase=min(15,int(clamp(1-self.life/self.max_life,0,1)*15));art=damian_wave_art129(phase,0,True)
        screen.blit(art,art.get_rect(center=self.pos))

class DamianMark:
    def __init__(self,owner,target,damage):
        self.owner=owner;self.team=owner.team;self.target=target;self.pos=target.pos.copy();self.life=1.5;self.damage=damage;self.radius=80.1
        self.generation=owner.damian_generation;self.target_life=getattr(target,'chester_life_id',0)
    def update(self,dt,obstacles,fighters,bears):
        owner=self.owner;t=self.target
        if not owner.alive or owner.damian_generation!=self.generation or not t.alive or getattr(t,'chester_life_id',0)!=self.target_life:
            if owner.damian_marks.get(t) is self:owner.damian_marks.pop(t,None)
            return False
        self.pos=t.pos.copy();self.life-=dt
        if self.life>1e-8:return True
        if owner.damian_marks.get(t) is self:owner.damian_marks.pop(t,None)
        damian_explode127(owner,self.pos,t,self.damage,fighters,bears);return False
    def draw(self):
        if not self.target.alive or not self.owner.alive:return
        progress=clamp(1-self.life/1.5,0,1)
        phase=int((progress*progress*42+progress*10))%16
        art=damian_wave_art129(phase,min(3,int(progress*4)),False)
        screen.blit(art,art.get_rect(center=self.target.pos))

def damian_mark127(owner,target,damage):
    if not owner.alive or not target.alive or target in owner.damian_marks:return
    mark=DamianMark(owner,target,damage);owner.damian_marks[target]=mark;current_new_shots.append(mark)

def damian_explode127(owner,pos,origin,damage,fighters,bears):
    if not owner.alive:return
    if len(current_effects)<160:current_effects.append(DamianWaveBurst129(pos))
    for e in (*fighters,*bears):
        if not e.alive or e.team==owner.team or not area_contains(pos,80.1,e.pos,e.radius):continue
        actual=e.hurt(damage,owner)
        if actual>0:
            normal_charge(owner,5.52)
            if e is not origin and e.alive:damian_mark127(owner,e,damage)
    damage_devices_area(owner,pos,80.1,damage)
    for o in active_objectives:
        if objective_area_contains(pos,80.1,o):area_objective(owner,o,damage)

class DamianSpeaker(DamageableDevice):
    def __init__(self,owner,center,index):
        self.owner=owner;self.team=owner.team;self.center=center.copy();self.index=index;self.normal=pygame.Vector2(1,0).rotate(index*36);self.pos=center+self.normal*150
        self.hp=self.max_hp=1500*summon_scale(owner);self.radius=DAMIAN_SPEAKER_RADIUS;self.alive=True;self.duration=5.;self.cast=owner.damian_cast
    def update(self,fighters,dt):
        self.duration-=dt
        if not self.owner.alive or self.owner.damian_cast!=self.cast or self.duration<=1e-8:self.alive=False
    def draw(self):
        img=damian_speaker_art127(self.index);screen.blit(img,img.get_rect(center=self.pos));draw_health_bar(self.pos.x,self.pos.y-20,self.hp,self.max_hp,42)

@lru_cache(maxsize=16)
@cache_render_asset134
def damian_speaker_art127(index):
    s=pygame.Surface((94,28),pygame.SRCALPHA);draw134.rect(s,(38,29,49),s.get_rect(),border_radius=5)
    draw134.rect(s,(166,51,79),s.get_rect().inflate(-4,-4),border_radius=4)
    draw134.rect(s,(164,191,45),s.get_rect().inflate(-4,-4),2,border_radius=4)
    for x in (16,47,78):
        draw134.circle(s,(101,90,119),(x,14),10);draw134.circle(s,(23,20,34),(x,14),10,2);draw134.circle(s,(245,151,68),(x,14),4)
    return pygame.transform.rotate(s,-index*36-90)

class DamianFlame:
    def __init__(self,owner):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.cast=owner.damian_cast;self.life=4.;self.tick=1.;self.radius=150.;self.damage=1200*1.05*gear_damage(owner)
    def update(self,dt,obstacles,fighters,bears):
        if not self.owner.alive or self.owner.damian_cast!=self.cast:return False
        step=min(dt,self.life);self.life-=step;self.tick-=step
        while self.tick<=1e-8:
            self.tick+=1.
            for e in (*fighters,*bears):
                if e.alive and e.team!=self.team and area_contains(self.pos,150,e.pos,e.radius):dot_hurt127(e,self.damage,self.owner)
            damage_devices_area(self.owner,self.pos,150,self.damage)
            for o in active_objectives:
                if objective_area_contains(self.pos,150,o):area_objective(self.owner,o,self.damage)
        return self.life>1e-8
    def draw(self):
        s=damian_flame_art127();screen.blit(s,s.get_rect(center=self.pos))

@lru_cache(maxsize=1)
@cache_render_asset134
def damian_flame_art127():
    s=pygame.Surface((301,301),pygame.SRCALPHA);draw134.circle(s,(255,90,20,55),(150,150),150);draw134.circle(s,(255,160,44,175),(150,150),149,3)
    for i in range(30):
        a=i*2.39996;r=20+((i*41)%125);x=150+math.cos(a)*r;y=150+math.sin(a)*r
        draw134.polygon(s,(255,144,46,115),[(x-6,y+5),(x+1,y-10),(x+7,y+4)])
    return s

class DamianWall(Obstacle):
    def __init__(self,rect,owner):super().__init__(rect);self.owner=owner;self.life=7.
    def draw(self):
        smooth_draw132.rect(screen,(36,28,45),self.rect,border_radius=3);smooth_draw132.rect(screen,(191,79,63),self.rect,2,border_radius=3)
        smooth_draw132.circle(screen,(111,98,133),self.rect.center,10);smooth_draw132.circle(screen,(239,151,72),self.rect.center,4)

class DamianMic:
    def __init__(self,owner,target):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.start=self.pos.copy();self.end=bounded_point(aimed_point(owner,target,219.9),12);self.flight=.5;self.wait=.25;self.radius=10.
        if not valid_position(self.end,9,current_obstacles):self.end=recover_actor_position(self.end,9,current_obstacles)
    def update(self,dt,obstacles,fighters,bears):
        if self.flight>0:
            self.flight=max(0.,self.flight-dt);self.pos=self.start.lerp(self.end,1-self.flight/.5);return True
        self.wait-=dt
        if self.wait>0:return True
        for e in (*fighters,*bears):
            if e.alive and e.team==self.team and not is_shadow(e) and self.pos.distance_squared_to(e.pos)<=(self.radius+e.radius)**2:
                heal_fighter(e,3200.,source=self.owner);return False
        return True
    def draw(self):
        p=self.pos;smooth_draw132.circle(screen,(90,230,143),p,13,2);smooth_draw132.line(screen,(43,36,57),p+(5,6),p+(-5,-5),6);smooth_draw132.circle(screen,(211,211,232),p+(-5,-5),6)

DAMIAN_PUNCH_WIDTH129=60.
DAMIAN_PUNCH_REACH129=80.1
DAMIAN_PUNCH_TIME129=.15

def damian_rect_hit129(origin,heading,target,radius,reach):
    delta=target-origin;along=delta.dot(heading);side=abs(delta.cross(heading))
    dx=max(0.,-along,along-reach);dy=max(0.,side-DAMIAN_PUNCH_WIDTH129*.5)
    return dx*dx+dy*dy<=radius*radius

def damian_in_fan127(origin,heading,target,radius):
    # Legacy helper name retained for compatibility; geometry is now rectangular.
    return damian_rect_hit129(origin,heading,target,radius,DAMIAN_PUNCH_REACH129)

class DamianPunch129:
    """One cast, growing rectangular reach, each actor/device hit at most once."""
    def __init__(self,owner,heading,kick,damage):
        self.owner=owner;self.team=owner.team;self.origin=owner.pos.copy();self.pos=self.origin.copy()
        self.heading=heading;self.side=pygame.Vector2(-heading.y,heading.x)
        self.radius=DAMIAN_PUNCH_REACH129+30.;self.reach=0.;self.life=DAMIAN_PUNCH_TIME129
        self.generation=owner.damian_generation;self.kick=kick;self.damage=damage;self.blast=800*hyper_damage(owner)
        self.seen=set();self.objective_hits=set();self.count=0;self.blocked_object=False
        self.hand=owner.damian_punch_side129;owner.damian_punch_side129=-self.hand
    def update(self,dt,obstacles,fighters,bears):
        owner=self.owner
        if not owner.alive or owner.damian_generation!=self.generation:return False
        self.life=max(0.,self.life-dt)
        if self.life<1e-8:self.life=0.
        self.reach=DAMIAN_PUNCH_REACH129*(1-self.life/DAMIAN_PUNCH_TIME129)
        barriers=active_windmills(fighters);devices=tuple(enemy_devices(self.team))
        speakers=tuple(d for d in devices if isinstance(d,DamianSpeaker))
        for e in (*fighters,*bears):
            if e in self.seen or not e.alive or e.team==self.team or not damian_rect_hit129(self.origin,self.heading,e.pos,e.radius,self.reach):continue
            if wall_blocks(self.origin,e.pos,obstacles) or windmill_blocks_path(self.team,self.origin,e.pos,0.,barriers):continue
            # Speaker collision is from the cast origin, not a moving owner.
            if any(d.alive and device_entry127(self.origin,e.pos,d,0.) is not None for d in speakers):continue
            self.seen.add(e);actual=e.hurt(self.damage,owner)
            if actual<=0:continue
            normal_charge(owner,12. if self.kick else 10.5);self.count+=1
            if not self.kick:add_effect(e.pos,30,(255,155,220),.19,4)
            if self.kick:
                if not e.alive:damian_explode127(owner,e.pos,e,self.blast,fighters,bears)
                else:
                    damian_mark127(owner,e,self.blast)
                    if push127(e,self.heading,120.) and owner.star==0 and not is_shadow(owner):e._damian_stun_wall127=True
        for d in devices:
            if not d.alive or d in self.seen or not damian_rect_hit129(self.origin,self.heading,d.pos,d.radius,self.reach) or wall_blocks(self.origin,d.pos,obstacles):continue
            self.seen.add(d);d.hurt(self.damage,owner);self.blocked_object=True
        for o in active_objectives:
            key=id(o)
            if key in self.objective_hits or o.get('hp',0)<=0 or o.get('team')==self.team or not damian_rect_hit129(self.origin,self.heading,o['pos'],o['r'],self.reach) or wall_blocks(self.origin,o['pos'],obstacles):continue
            self.objective_hits.add(key);area_objective(owner,o,self.damage);self.blocked_object=True
        if self.life>0:return True
        if not self.kick:
            owner.damian_hits=min(2,owner.damian_hits+self.count) if self.count and not self.blocked_object else 0
            owner.damian_ready=5. if owner.damian_hits==2 else 0.
        return False
    def draw(self):
        if self.kick:return
        # Broad sound-energy fist, with a fixed ground hitbox underneath.
        p=self.origin+pygame.Vector2(0,-9);h=self.heading;side=self.side
        reach=max(10.,self.reach)
        def point(x,y):return p+h*x+side*y
        def band(start,end,half,color):
            smooth_draw132.polygon(screen,color,[point(start,-half*.72),point(end,-half),point(end,half),point(start,half*.72)])
        if graphics_level:
            band(4,reach,34,(128,43,117));band(6,reach,29,(204,65,158))
            if graphics_level==2:
                for offset in (-23,23):
                    smooth_draw132.line(screen,(255,158,222),point(max(3,reach-43),offset),point(reach,offset),4)
        band(5,reach,25,(244,103,190));band(8,reach,17,(255,171,224))
        # Angular wrist and oversized clenched knuckles; no new surfaces per draw.
        smooth_draw132.polygon(screen,(84,29,86),[point(reach-19,-24),point(reach-5,-32),point(reach-3,-32),point(reach+3,-22),point(reach+3,22),point(reach-4,32),point(reach-6,32),point(reach-19,23)])
        smooth_draw132.polygon(screen,(255,141,214),[point(reach-15,-21),point(reach-9,-28),point(reach-3,-28),point(reach,-19),point(reach,19),point(reach-3,28),point(reach-9,28),point(reach-15,21)])
        for offset in (-15,0,15):
            smooth_draw132.line(screen,(255,235,250),point(reach-9,offset),point(reach-1,offset),3)
        smooth_draw132.line(screen,(255,235,250),point(reach-13,-20),point(reach-13,20),3)

class Damian(Fighter):
    def _attack74(self,target,shots,fighters,bears):
        if not normal_attack_ready(self) or blocked63(self):return
        kick=self.damian_hits>=2 and self.damian_ready>0;heading=direction(self.pos,target)
        damage=(1760 if kick else self.damage)*hyper_damage(self);self.ammo-=1;self.attack_cooldown=.2;self.heal_delay=3.;self.reveal=1.5;animate(self,target)
        if kick:self.damian_hits=0;self.damian_ready=0.;self.damian_fast=1.5
        self._damian_last_kick129=kick
        shot=DamianPunch129(self,heading,kick,damage)
        if kick:
            # Preserve the existing instantaneous kick; only regular punches extend over time.
            shot.update(DAMIAN_PUNCH_TIME129,current_obstacles,fighters,bears)
            add_effect(self.pos+heading*50,30,(218,118,238),.22,3)
        else:shots.append(shot)
    def _super74(self,target,shots,fighters,bears):
        if blocked63(self) or is_shadow(self) or self.super_charge<100:return
        self.damian_cast+=1
        for d in current_totems:
            if isinstance(d,DamianSpeaker) and d.owner is self:d.alive=False
        jump127(self,target,180.,1.)
        if self.star==1:self.damian_hits=2;self.damian_ready=5.
    def resolve_super_landing(self,fighters,bears):
        if not self.jump_landing_pending:return
        self.jump_landing_pending=False
        speakers=[DamianSpeaker(self,self.pos,i) for i in range(10)]
        current_totems.extend(speakers)
        # Resolve every initial overlap, even when an enemy is motionless.
        overlaps=[]
        for e in (*fighters,*bears):
            if not damian_grounded128(e) or e.team==self.team or getattr(e,'respawn_protection',0)>0:continue
            hit=min((d for d in speakers if device_entry127(e.pos,e.pos,d,movement_radius(e)) is not None),key=lambda d:e.pos.distance_squared_to(d.pos),default=None)
            if hit is not None:overlaps.append((e,hit))
        for e,d in overlaps:damian_bounce128(e,d,True,current_obstacles,e.pos.copy())
        if self.hyper_jump or hyper_on(self):current_new_shots.append(DamianFlame(self))
        add_effect(self.pos,150,(230,110,61),.4,4)
    def _gadget74(self,target,bears,fighters=None):
        if blocked63(self) or is_shadow(self) or self.gadget_cd>0:return
        if self.gadget_choice==0:current_new_shots.append(DamianMic(self,target))
        else:
            end=bounded_point(aimed_point(self,target,219.9),15);v=direction(self.pos,end);side=pygame.Vector2(-v.y,v.x)
            if abs(side.x)>abs(side.y):side=pygame.Vector2(1,0)
            else:side=pygame.Vector2(0,1)
            cells=[]
            for i in (-1,0,1):
                p=end+side*i*30;rect=pygame.Rect(0,0,30,30);rect.center=(ARENA.left+15+round((p.x-ARENA.left-15)/30)*30,ARENA.top+15+round((p.y-ARENA.top-15)/30)*30)
                if ARENA.contains(rect) and not any(not o.bush and o.rect.colliderect(rect) for o in current_obstacles):cells.append(DamianWall(rect,self))
            if not cells:return
            cells=place_damian_walls128(cells, current_obstacles, tuple(dict.fromkeys((self,*(fighters or active_fighters),*bears,*active_bears))))
            if not cells:return
            if isinstance(current_obstacles,ObstacleList):current_obstacles._walls127.extend(cells)
        self.gadget_cd=gadget_cooldown(self)
    def _update74(self,dt,shots=None):
        super()._update74(dt,shots)
        if not self.alive:return
        self.damian_fast=max(0.,self.damian_fast-dt)
        if self.damian_hits==2:
            self.damian_ready=max(0.,self.damian_ready-dt)
            if self.damian_ready<=1e-8:self.damian_hits=0
    def _draw74(self):
        super()._draw74()
        if self.alive:
            x,y=self.pos.x,self.pos.y-self.jump_height;v=self.damian_ready/5 if self.damian_hits==2 else self.damian_hits*.5
            smooth_draw132.rect(screen,(48,30,42),(x-22,y-77,44,5),border_radius=2)
            if v>0:smooth_draw132.rect(screen,(255,109,46) if self.damian_hits==2 else (255,195,65),(x-22,y-77,round(44*v),5),border_radius=2)

def dot_hurt127(target,damage,source=None):
    # DOT bypasses only the new brawlers' jump immunity, not spawn shields.
    if getattr(target,'name',None) in ('서지','데미안') and (target.jump_timer>0 or target.jump_landing_pending):
        timer,pending=target.jump_timer,target.jump_landing_pending;target.jump_timer=0.;target.jump_landing_pending=False
        try:return target.hurt(damage,source)
        finally:
            if target.alive:target.jump_timer=timer;target.jump_landing_pending=pending
    return target.hurt(damage,source)

def damian_device_blocks127(actor,end):
    for d in enemy_devices(actor.team):
        if isinstance(d,DamianSpeaker) and device_entry127(actor.pos,end,d,0.) is not None:return True
    return False

def clear_damian_walls127(obstacles):
    if isinstance(obstacles,ObstacleList) and obstacles._walls127:
        obstacles[:]=[o for o in obstacles if not isinstance(o,DamianWall)];obstacles._walls127.clear()

def actor_terrain127(actor,obstacles):
    if getattr(actor,'respawn_protection',0)<=0 or not isinstance(obstacles,ObstacleList) or not obstacles._walls127:return obstacles
    key=('spawn_pass127',)
    if key not in obstacles._index:obstacles._index[key]=ObstacleList(o for o in obstacles if not isinstance(o,DamianWall))
    return obstacles._index[key]

def device_entry127(a,b,device,radius):
    if isinstance(device,DamianSpeaker):
        # The rendered speaker is a tangential 94x28 rectangle, rather than
        # a huge circular hitbox. Transform to local radial/tangent axes.
        n=device.normal;delta=b-a;v=a-device.pos
        u=(v.dot(n),v.cross(n));d=(delta.dot(n),delta.cross(n));lo,hi=0.,1.
        for x,dx,extent in zip(u,d,(14+radius,47+radius)):
            if abs(dx)<1e-12:
                if abs(x)>extent:return None
                continue
            t1,t2=sorted(((-extent-x)/dx,(extent-x)/dx));lo=max(lo,t1);hi=min(hi,t2)
            if lo>hi:return None
        return lo
    return segment_circle_entry(a,b,device.pos.x,device.pos.y,radius+device.radius)

def damian_grounded128(e):
    return e.alive and not (getattr(e,'jump_timer',0)>0 or getattr(e,'jump_landing_pending',False) or getattr(e,'lift_timer',0)>0 or is_floating(e) or getattr(e,'mortis_bat',False))

def speaker_landing128(e,desired,obstacles):
    r=movement_radius(e);terrain=actor_terrain127(e,obstacles)
    speakers=tuple(d for d in current_totems if isinstance(d,DamianSpeaker) and d.alive and d.owner.alive and d.team!=e.team and d.cast==d.owner.damian_cast)
    def legal(q):
        return valid_position(q,r,terrain) and not any(device_entry127(q,q,d,r) is not None for d in speakers if q.distance_squared_to(d.pos)<(65+r)**2)
    q=clamp_actor(desired,r)
    if legal(q):return q
    q2=recover_actor_position(q,r,terrain)
    if legal(q2):return q2
    for radius in (4,8,16,24,32,48,64,96,128,180,240):
        candidates=[clamp_actor(q+pygame.Vector2(radius,0).rotate(a),r) for a in range(0,360,30)]
        best=min((p for p in candidates if legal(p)),key=lambda p:p.distance_squared_to(desired),default=None)
        if best is not None:return best
    return q2

def damian_bounce128(e,d,inside,obstacles,contact):
    if getattr(e,'respawn_protection',0)>0:return
    # Apply the damage BEFORE granting the half-second airborne immunity.
    n=direction(d.center,contact);e._damian_stun_wall127=False
    if inside:
        d.alive=False;d.hp=0.
        actual=e.hurt(800*hyper_damage(d.owner),d.owner)
        if actual>0:normal_charge(d.owner,5.)
        add_effect(d.pos,23,(255,174,100),.22,3)
    if not e.alive:return
    desired=contact+n*(-42. if inside else 42.)
    # Outside contact must finish outside; inside contacts head to center.
    if not inside:
        desired=d.center+n*max((desired-d.center).length(),150+movement_radius(e)+16.)
    e.pos=contact.copy();e.lift_end=speaker_landing128(e,desired,obstacles)
    e.lift_timer=.5;e.lift_root=False;e._damian_bounce128=True
    if isinstance(e,Fighter):cancel_for_float(e)
    else:e.knockback_timer=0.;e.swipe_timer=0.
    drop_knocked_ball(e)
    if hasattr(e,'ai_path'):e.ai_path.clear();e.ai_path_timer=0.

def place_damian_walls128(cells,obstacles,actors):
    # Plan wall creation and safe displacements together. Roll back only cells
    # that would make an actor impossible to place; never trap an actor.
    cells=list(cells)
    while cells:
        terrain=ObstacleList([*obstacles,*cells]);moves=[];failed=None
        for e in actors:
            if not e.alive or getattr(e,'respawn_protection',0)>0 or not damian_grounded128(e):continue
            r=movement_radius(e)
            overlap=[o for o in cells if circle_rect_overlap(e.pos,r,o.rect)]
            if not overlap:continue
            q=speaker_landing128(e,e.pos,terrain)
            if not valid_position(q,r,terrain):failed=overlap;break
            moves.append((e,q))
        if failed is not None:
            cells=[o for o in cells if o not in failed];continue
        obstacles.extend(cells)
        for e,q in moves:
            e.pos=q;e._prev68=q.copy()
            if hasattr(e,'ai_path'):e.ai_path.clear();e.ai_path_timer=0.
        return cells
    return []

def tick_damian127(fighters,bears,obstacles,dt):
    # Scan deployables once, not once per actor or projectile. No ring work
    # when Damian has not placed a super. Static terrain cache changes only
    # when a temporary wall is created/destroyed/expired.
    walls=obstacles._walls127 if isinstance(obstacles,ObstacleList) else [o for o in obstacles if isinstance(o,DamianWall)]
    if walls:
        expired=[];live=[]
        for o in walls:
            if o not in obstacles:continue
            o.life-=dt
            if o.life<=1e-8:expired.append(o)
            else:live.append(o)
        if expired:obstacles[:]=[o for o in obstacles if o not in expired]
        if isinstance(obstacles,ObstacleList):obstacles._walls127=live
    rings={}
    for d in current_totems:
        if isinstance(d,DamianSpeaker) and d.alive and d.owner.alive and d.owner.damian_cast==d.cast:
            key=d.owner
            if key not in rings:rings[key]=(d.center,{})
            rings[key][1][d.index]=d
    if not rings:return
    for e in (*fighters,*bears):
        if not damian_grounded128(e) or getattr(e,'respawn_protection',0)>0:continue
        old=getattr(e,'_prev68',e.pos);new=e.pos;b=new-old;A=b.length_squared()
        if getattr(e,'_air127',False):old=new.copy();b=new-old;A=0.
        best=None
        for owner,(center,sectors) in rings.items():
            if owner.team==e.team:continue
            a=old-center;end=new-center;inside=a.length_squared()<150**2
            radius=movement_radius(e);radial=150-radius-9 if inside else 150+radius+9
            # A stationary actor or a just-landed actor may overlap the ring.
            if abs(end.length()-150)<radius+19:
                idx=int((math.degrees(math.atan2(end.y,end.x))+18)%360//36)
                d=sectors.get(idx)
                if d is not None and d.alive and device_entry127(new,new,d,radius) is not None:
                    hit=(1.,d,inside,new.copy())
                    if best is None or hit[0]<best[0]:best=hit
            if A<1e-10:continue
            outward=end.length_squared()>a.length_squared()
            if inside and (not outward or end.length_squared()<radial**2):continue
            if not inside and (outward or end.length_squared()>radial**2):continue
            B=2*a.dot(b);C=a.length_squared()-radial*radial;disc=B*B-4*A*C
            if disc<0:continue
            root=math.sqrt(disc);t=(-B+root)/(2*A) if inside else (-B-root)/(2*A)
            if t>1:continue
            t=max(0.,t);q=old.lerp(new,t);v=q-center
            idx=int((math.degrees(math.atan2(v.y,v.x))+18)%360//36);d=sectors.get(idx)
            if d is None or not d.alive:continue
            if best is None or t<best[0]:best=(t,d,inside,q)
        if best is not None:
            _,d,inside,q=best
            damian_bounce128(e,d,inside,obstacles,q)

def ai_new127(bot,fighters,bears,dt,obstacles,shots):
    if blocked63(bot):return
    enemy=get_target(bot,fighters,bears)
    if enemy is None:
        if bot.name=='서지' and bot.super_charge>=100 and bot.surge_stage<3:
            bot.use_super(bot.pos,shots,fighters,bears)
            if bot.super_charge<100 or bot.jump_timer>0:return
        search_for_enemy(bot,dt,obstacles)
        return
    dist=bot.pos.distance_to(enemy.pos);clear=not wall_blocks(bot.pos,enemy.pos,obstacles)
    if bot.name=='서지':
        if bot.super_charge>=100 and (bot.surge_stage<3 or dist<100):
            bot.use_super(enemy.pos if dist<150 else bot.pos,shots,fighters,bears)
            if bot.super_charge<100 or bot.jump_timer>0:return
        if bot.gadget_cd<=0 and ((bot.gadget_choice==0 and clear and dist<bot.attack_range) or (bot.gadget_choice==1 and dist<120 and bot.hp<bot.max_hp*.8)):bot.use_gadget(bot.pos,bears,fighters)
        if dist>bot.attack_range*.85 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
        elif dist<bot.attack_range*.35:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*100,dt,obstacles)
    else:
        if bot.super_charge>=100 and 65<dist<215:
            bot.use_super(enemy.pos,shots,fighters,bears)
            if bot.super_charge<100 or bot.jump_timer>0:return
        if bot.gadget_cd<=0:
            if bot.gadget_choice==0 and bot.hp<=bot.max_hp-2500:bot.use_gadget(bot.pos,bears,fighters)
            elif bot.gadget_choice==1 and bot.hp<bot.max_hp*.35 and dist>100:bot.use_gadget(bot.pos+direction(bot.pos,enemy.pos)*60,bears,fighters)
        if dist>50 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
    if normal_attack_ready(bot) and dist<=bot.attack_range+enemy.radius and clear:bot.attack(lead68(bot,enemy),shots,fighters,bears)

@lru_cache(maxsize=96)
def new_art127(name,facing,step,flash):
    s=pygame.Surface((256,256),pygame.SRCALPHA);d=hd_draw
    # Native Arena Brawlers 64px silhouette, rendered at 4x and cached.
    if name.startswith('서지'):
        stage=int(name.rsplit(':',1)[1]) if ':' in name else 0
        outline=(63,34,55);red=(225,53,92);gold=(255,193,46);blue=(79,218,244)
        if stage>=1:
            for sign in (-1,1):d.polygon(s,outline,[(32+sign*10,24),(32+sign*27,12),(32+sign*27,32),(32+sign*12,39)]);d.polygon(s,gold,[(32+sign*12,24),(32+sign*24,16),(32+sign*24,30),(32+sign*12,35)])
        for x in (20,34):d.rect(s,outline,(x,43+step*(1 if x==20 else -1),12,12),border_radius=3);d.rect(s,red,(x+2,44+step*(1 if x==20 else -1),8,8),border_radius=2)
        d.rect(s,outline,(15,24,34,24),border_radius=7);d.rect(s,red,(18,26,28,19),border_radius=6)
        for x in (8,46):d.rect(s,outline,(x,26,10,19),border_radius=4);d.rect(s,gold,(x+2,28,6,13),border_radius=2)
        d.circle(s,outline,(32,35),7);d.polygon(s,blue,[(33,28),(27,36),(32,36),(30,42),(38,33),(33,33)])
        d.rect(s,outline,(18,8,28,22),border_radius=6);d.rect(s,gold,(20,10,24,18),border_radius=5)
        d.rect(s,(238,238,247),(22,16,20,10),border_radius=3)
        if stage>=2:d.polygon(s,(35,44,80),[(21,15),(32,18),(43,15),(40,23),(24,23)]);d.line(s,blue,(23,17),(29,19),1)
        else:
            for x in (27,37):d.rect(s,(47,39,69),(x-2,18,4,5),border_radius=1)
        if stage>=3:d.rect(s,outline,(48,13,5,34),border_radius=2);d.rect(s,blue,(49,13,3,25),border_radius=2)
    else:
        ink=(38,29,48);skin=(246,218,188);steel=(118,161,193);light=(193,229,247);pink=(229,38,86);green=(156,188,36)
        # Damian: mohawk, winged metal helmet, black eye paint, leather vest,
        # skull buckle, lime wrist wraps and handheld microphone.
        for x in (19,35):
            y=45+step*(1 if x==19 else -1)
            d.rect(s,ink,(x,y,12,12),border_radius=3);d.rect(s,steel,(x+1,y+1,10,8),border_radius=2)
            d.polygon(s,light,[(x+2,y+2),(x+9,y+1),(x+10,y+5),(x+4,y+8)])
            d.rect(s,(243,222,164),(x+1,y+9,10,2),border_radius=1)
        d.rect(s,ink,(15,25,34,24),border_radius=7);d.rect(s,skin,(19,27,26,18),border_radius=5)
        d.polygon(s,(33,32,49),[(15,25),(25,25),(22,35),(17,39),(13,34)])
        d.polygon(s,(33,32,49),[(49,25),(39,25),(42,35),(47,39),(51,34)])
        d.line(s,(210,127,106),(28,38),(38,31),2)
        d.rect(s,ink,(18,42,28,8),border_radius=2);d.rect(s,(135,85,49),(20,44,24,5),border_radius=1)
        d.polygon(s,ink,[(24,39),(29,41),(32,39),(35,41),(40,39),(38,49),(32,52),(26,49)])
        d.polygon(s,green,[(26,41),(30,43),(32,41),(34,43),(38,41),(36,48),(32,50),(28,48)])
        d.polygon(s,ink,[(27,43),(31,45),(29,47),(27,46)]);d.polygon(s,ink,[(37,43),(33,45),(35,47),(37,46)])
        d.circle(s,ink,(12,35),8);d.circle(s,skin,(12,35),6);d.rect(s,green,(7,30,9,6),border_radius=2)
        d.circle(s,ink,(51,35),8);d.circle(s,skin,(51,35),6);d.rect(s,steel,(46,28,10,6),border_radius=2)
        d.line(s,ink,(52,35),(48,25),6);d.line(s,steel,(52,35),(48,25),3);d.circle(s,ink,(46,23),6);d.circle(s,(82,106,135),(46,23),4)
        d.line(s,(144,170,188),(43,22),(49,24),1)
        d.circle(s,ink,(32,18),15);d.circle(s,skin,(32,20),12)
        for sign in (-1,1):
            d.polygon(s,ink,[(32+sign*9,14),(32+sign*24,2),(32+sign*20,16),(32+sign*12,20)])
            d.polygon(s,steel,[(32+sign*11,14),(32+sign*22,5),(32+sign*18,15),(32+sign*13,17)])
        d.polygon(s,ink,[(24,8),(26,2),(32,0),(38,2),(39,9),(33,14)])
        d.polygon(s,pink,[(26,8),(28,3),(32,1),(36,3),(37,9),(32,13)])
        d.polygon(s,ink,[(18,12),(23,8),(32,12),(41,8),(46,12),(44,21),(32,17),(20,21)])
        d.polygon(s,steel,[(20,12),(24,10),(32,14),(40,10),(44,12),(42,18),(32,15),(22,18)])
        d.line(s,light,(21,12),(32,15),1);d.line(s,light,(32,15),(43,12),1)
        d.polygon(s,ink,[(21,19),(30,20),(28,26),(23,24)]);d.polygon(s,ink,[(43,19),(34,20),(36,26),(41,24)])
        d.line(s,(255,220,58),(24,20),(28,21),2);d.line(s,(255,220,58),(36,21),(40,20),2)
        d.rect(s,ink,(27,25,10,5),border_radius=2);d.rect(s,(255,249,231),(28,26,8,2),border_radius=1)
        d.polygon(s,pink,[(28,30),(31,32),(34,30),(37,30),(34,35),(30,35)])
    if facing<0:s=pygame.transform.flip(s,True,False)
    if flash:s.fill((70,70,70,0),special_flags=pygame.BLEND_RGBA_ADD)
    return s

GADGETS['서지']=[('파워 서지','5초간 궁·하차 충전율 +30%. (15초)'),('파워 실드','2초 내 첫 피해 50% 감소, 탄약 1개 회복. (22초)')]
STAR_NAMES['서지']=('맥시멈 블래스트','업그레이드 백업')
STAR_DESCRIPTIONS['서지']=('기본 탄환 벽 반사 무제한, 남은 사거리 유지.','첫 스폰과 부활 시 궁극기 100% 충전.')
BUFFIES['서지']=('5초간 재장전 속도 +30% (2초 → 1.538초)','피격 방어 성공 시 기본 쿨타임 6.6초 차감','벽 반사마다 ±30° 추가 2발, 4타일, 적중 시 한 번 더 분열','2회 이상 강화 상태에서 궁 사용 시 2초간 이동 +50%')
PASSIVE_INFO['서지']=('4단계 성장','궁 사용 시 이동속도 705→855, 다음 사거리 6.67→8.67, 마지막 분열 2→6발.','사망 시 초기화. 분열탄 사거리 4타일. 하차 추가 사거리·자동 분열 없음.')
ROLES['서지']='대미지 딜러'
GADGETS['데미안']=[('영혼의 치유','7.33타일 마이크 투척, 먼저 밟은 아군 HP 3200 회복. (15초)'),('소리의 벽','7.33타일 내 수직 3타일 벽, 7초 유지, 파괴 가능. (20초)')]
STAR_NAMES['데미안']=('관중 난동','무식한 주먹질')
STAR_DESCRIPTIONS['데미안']=('발차기 넉백으로 일반 벽에 충돌 시 0.5초 기절. 궁 스피커 제외.','궁극기 사용 즉시 강화 평타 게이지 100%.')
PASSIVE_INFO['데미안']=('파워 트리오','적 명중 2회(각 50%)로 강화. 빗나가거나 오브젝트 적중 시 초기화. 완충 5초, 발차기 4타일 넉백 및 1.5초 이속 +30%.','평타 직사각형 폭 2타일, 0.15초 전개. 음파 표식 1.5초 후 800 폭발(2.67타일), 무제한 연쇄. 사망 시 취소.')
ROLES['데미안']='탱커'

# ===== src/brawlers/registry.py =====
BRAWLER_CLASSES = {'셸리': Shelly, '엘 프리모': ElPrimo, '니타': Nita, '모티스': Mortis, '보': Bo, '포코': Poco, '발리': Barley, '파이퍼': Piper, '미나': Mina, '에드거': Edgar, '메그': Meg, '스타 노바': StarNova, '시리우스': Sirius, '더그': Doug, '체스터': Chester, '스파크': Spark, '서지': Surge, '데미안': Damian}

def create_fighter(x,y,team,name,human=False):
    return BRAWLER_CLASSES[name](x,y,team,name,human)


# --- progression / ranks / trophy road -------------------------------------------------------

# ===== src/save/progression.py =====
RANK_STEPS = [
    (0, '브론즈 I'), (25, '브론즈 II'), (50, '브론즈 III'),
    (75, '실버 I'), (100, '실버 II'), (150, '실버 III'),
    (200, '골드 I'), (300, '골드 II'), (400, '골드 III'),
    (500, '다이아 I'), (650, '다이아 II'), (800, '다이아 III'),
    (1000, '마스터')
]

def ensure_upgrade_profile_defaults():
    profile.setdefault('coins', 0)
    profile.setdefault('points', 0)
    profile.setdefault('road_claimed', 0)
    profile.setdefault('xp_total', 0)
    profile.setdefault('_last_reward', {'xp': 0, 'coins': 0, 'road': 0, 'delta': 0, 'rank': ''})
    for name in NAMES:
        data = profile['brawlers'].setdefault(name, {'level': 11, 'trophies': 0, 'skin': 0})
        data.setdefault('xp', 0)
        data.setdefault('matches', 0)
        data.setdefault('wins', 0)
        data.setdefault('best_trophies', data.get('trophies', 0))
        data.setdefault('streak', 0)
        data.setdefault('skin', 0)
        data.setdefault('title', '')
ensure_upgrade_profile_defaults()

def rank_info_from_trophies(trophies):
    label = RANK_STEPS[0][1]
    current_floor = RANK_STEPS[0][0]
    next_floor = None
    for floor, name in RANK_STEPS:
        if trophies >= floor:
            label = name
            current_floor = floor
        elif next_floor is None:
            next_floor = floor
            break
    progress = 1.0 if next_floor is None else clamp((trophies - current_floor) / max(1, next_floor - current_floor), 0, 1)
    remain = 0 if next_floor is None else max(0, next_floor - trophies)
    return label, progress, remain

def brawler_rank_info(name):
    data = profile['brawlers'][name]
    return rank_info_from_trophies(int(data.get('trophies', 0)))

def reward5(p, result):
    if active_mode in ('연습장',*PVE_MODES) or getattr(p, 'practice71', False):
        return
    ensure_upgrade_profile_defaults()
    before_total = int(profile.get('trophies', 0))
    apply_match_reward(p, result)
    data = profile['brawlers'][p.name]
    won = match_won(p,result)
    xp_gain = 30 + min(20, int(p.stat_kills) * 6) + min(18, int(p.stat_heal) // 900) + min(24, int(p.stat_damage) // 2200)
    xp_gain += 10 if won else 0
    coin_gain = 8 if won else 3
    data['xp'] = int(data.get('xp', 0)) + xp_gain
    data['best_trophies'] = max(int(data.get('best_trophies', 0)), int(data.get('trophies', 0)))
    data['streak'] = (int(data.get('streak', 0)) + 1) if won else int(data.get('streak',0)) if '무승부' in result else 0
    profile['xp_total'] = int(profile.get('xp_total', 0)) + xp_gain
    profile['coins'] = int(profile.get('coins', 0)) + coin_gain
    road_bonus = 0
    next_goal = int(profile.get('road_claimed', 0)) + 50
    while int(profile.get('trophies', 0)) >= next_goal:
        road_bonus += 50
        profile['coins'] = int(profile.get('coins', 0)) + 50
        profile['points'] = int(profile.get('points', 0)) + 25
        profile['road_claimed'] = next_goal
        next_goal += 50
    rank_label, _, _ = brawler_rank_info(p.name)
    profile['_last_reward'] = {
        'xp': xp_gain,
        'coins': coin_gain,
        'road': road_bonus,
        'delta': int(profile.get('trophies', 0)) - before_total,
        'rank': rank_label,
    }

def next_trophy_road_goal():
    return int(profile.get('road_claimed', 0)) + 50

# --- map themes -------------------------------------------------------------------------------

# ===== src/graphics/themes.py =====
THEMES82 = {
    'grass': dict(bg=(42,113,78), tile_a=(59,140,85), tile_b=(64,150,93), line=(74,165,102), border=(224,193,125),
                  water=(36,123,188), water_hi=(122,220,244), bush=(34,117,55), bush_hi=(56,180,76),
                  wall=(130,77,44), wall_top=(221,157,90), wall_shadow=(36,67,52), steel=(84,94,114), steel_top=(176,189,205)),
    'desert': dict(bg=(148,118,64), tile_a=(170,136,79), tile_b=(181,146,89), line=(196,164,108), border=(232,198,116),
                   water=(61,137,181), water_hi=(145,226,244), bush=(105,121,56), bush_hi=(136,164,72),
                   wall=(152,104,58), wall_top=(224,177,109), wall_shadow=(88,61,31), steel=(104,100,96), steel_top=(193,191,187)),
    'city': dict(bg=(51,65,81), tile_a=(69,87,108), tile_b=(77,96,119), line=(103,124,150), border=(171,187,211),
                 water=(53,104,151), water_hi=(138,204,238), bush=(48,94,74), bush_hi=(70,146,106),
                 wall=(111,79,63), wall_top=(184,145,123), wall_shadow=(48,51,59), steel=(96,112,131), steel_top=(202,214,229)),
    'space': dict(bg=(24,25,52), tile_a=(38,45,88), tile_b=(48,57,104), line=(108,119,198), border=(210,187,103),
                  water=(81,77,160), water_hi=(174,161,255), bush=(67,88,118), bush_hi=(117,147,203),
                  wall=(86,64,130), wall_top=(144,117,204), wall_shadow=(26,24,49), steel=(94,104,145), steel_top=(197,206,244)),
}
THEME_BY_MODE82 = {
    '브롤 볼': 'city',
    '젬 그랩': 'space',
    '핫존': 'desert',
    '하이스트': 'city',
    '쇼다운': 'grass',
    '듀오 쇼다운': 'grass',
    '녹아웃': 'desert',
    '1대1': 'grass',
    '연습장': 'city',
}
CURRENT_THEME82 = 'grass'

def theme82():
    return THEMES82[CURRENT_THEME82]

def rebuild_field_surface82():
    global field_surface
    c = theme82()
    field_surface = NativeSurface134(world_surface.get_size())
    field_surface.fill(c['bg'])
    for x in range(ARENA.left, ARENA.right, TILE):
        for y in range(ARENA.top, ARENA.bottom, TILE):
            base = c['tile_a'] if ((x - ARENA.left)//TILE + (y - ARENA.top)//TILE) % 2 == 0 else c['tile_b']
            draw134.rect(field_surface, base, (x, y, TILE, TILE))
            draw134.line(field_surface, c['line'], (x + 2, y + 1), (x + TILE - 2, y + 1))
    draw134.rect(field_surface, c['border'], ARENA, 4)
    # subtle decorations so each mode feels more distinct
    if CURRENT_THEME82 == 'space':
        rnd = random.Random(82)
        for _ in range(120):
            draw134.circle(field_surface, (255,255,255, rnd.randint(60,170)), (rnd.randint(ARENA.left, ARENA.right), rnd.randint(ARENA.top, ARENA.bottom)), rnd.randint(1, 2))
    elif CURRENT_THEME82 == 'desert':
        for x in range(ARENA.left + 15, ARENA.right, 90):
            draw134.arc(field_surface, (205,174,111), (x, ARENA.top + 20 + ((x//30)%2)*8, 40, 20), 0.2, 3.1, 2)
    elif CURRENT_THEME82 == 'city':
        for x in range(ARENA.left + 5, ARENA.right, 120):
            draw134.line(field_surface, (88,104,126), (x, ARENA.top), (x, ARENA.bottom), 1)
        for y in range(ARENA.top + 5, ARENA.bottom, 120):
            draw134.line(field_surface, (88,104,126), (ARENA.left, y), (ARENA.right, y), 1)

@lru_cache(maxsize=96)
def tile_sprite(kind, w, h):
    c = theme82()
    surf = pygame.Surface(((w + 16)*2, (h + 16)*2), pygame.SRCALPHA)
    r = pygame.Rect(4, 4, w, h)
    if kind == 'water':
        asset_draw132.rect(surf, c['water'], r, border_radius=6)
        asset_draw132.line(surf, c['water_hi'], (r.x + 4, r.y + 9), (r.right - 5, r.y + 9), 2)
        asset_draw132.line(surf, c['water_hi'], (r.x + 8, r.y + 18), (r.right - 9, r.y + 18), 2)
        asset_draw132.rect(surf,tuple(max(0,x-25) for x in c['water']),r,2,border_radius=6)
        return native_scale134(surf,(w+16,h+16))
    if kind == 'bush':
        asset_draw132.rect(surf, c['bush'], r, border_radius=6)
        for i in range(6):
            px = r.x + 5 + (i * 9) % max(10, w - 6)
            py = r.y + 6 + (i * 7) % max(10, h - 6)
            asset_draw132.circle(surf, c['bush_hi'], (px, py), 7)
            asset_draw132.line(surf,tuple(max(0,x-23) for x in c['bush_hi']),(px,py+3),(px-3,py-3),2)
        return native_scale134(surf,(w+16,h+16))
    shadow = c['wall_shadow']
    body = c['steel'] if kind == 'steel' else c['wall']
    top = c['steel_top'] if kind == 'steel' else c['wall_top']
    asset_draw132.rect(surf, shadow, r.move(3, 5), border_radius=6)
    asset_draw132.rect(surf, body, r, border_radius=6)
    top_r = r.inflate(-4, -8)
    top_r.y = r.y + 1
    asset_draw132.rect(surf, top, top_r, border_radius=5)
    asset_draw132.line(surf, tuple(min(255, x + 20) for x in top), top_r.topleft, top_r.topright, 2)
    if kind == 'steel':
        for q in (top_r.topleft,top_r.topright,top_r.bottomleft,top_r.bottomright):asset_draw132.circle(surf,tuple(max(0,x-35) for x in body),(clamp(q[0],r.left+5,r.right-5),clamp(q[1],r.top+5,r.bottom-8)),2)
    else:
        asset_draw132.line(surf,shadow,(r.left+2,r.bottom-7),(r.right-2,r.bottom-7),2)
        asset_draw132.line(surf,shadow,(r.centerx,r.bottom-7),(r.centerx,r.bottom-1),2)
    return native_scale134(surf,(w+16,h+16))

# Obstacle.draw already uses tile_sprite(); rebuild theme and clear the cache per match.
def apply_visual_theme82(mode):
    global CURRENT_THEME82
    CURRENT_THEME82 = THEME_BY_MODE82.get(mode, 'grass')
    tile_sprite.cache_clear()
    rebuild_field_surface82()

rebuild_field_surface82()

# --- polished HUD / result screen -------------------------------------------------------------

# ===== src/ui/results.py =====
def draw_center_banner82(text, color=YELLOW, sub=None):
    w = min(680, max(260, 30 + len(text) * 18))
    rect = pygame.Rect(500 - w // 2, 92, w, 92)
    ui_card(rect, (26, 41, 76), False, 18)
    ui_label(text, rect.centerx, rect.y + 17, color, UI_HERO)
    if sub:
        ui_label(sub, rect.centerx, rect.y + 62, WHITE, FONT)

def draw_battle_hud(p, fs, mode, score, objs, elapsed, auto_aim, overtime, round_number, respawns, spectator=None, message='', steps=0, shots=0, ending=None):
    draw_battle_hud_base(p, fs, mode, score, objs, elapsed, auto_aim, overtime, round_number, respawns, spectator, message, steps, shots, ending)
    # Bigger mid-screen announcements so the finish countdown and start countdown stand out.
    if message:
        if message == 'BRAWL!':
            draw_center_banner82('BRAWL!', UI_GOLD, mode)
        elif message.startswith('시작까지 '):
            draw_center_banner82(message.replace('시작까지 ', ''), UI_GOLD, '경기 시작 카운트다운')
        elif '승리까지' in message or '연장전' in message:
            draw_center_banner82(message, (255, 220, 90))
        elif '무적' in message and p.alive:
            draw_center_banner82(message, (170, 235, 255))
        elif mode in ROUND_MODES and message:
            draw_center_banner82(message, WHITE)
    # Show rank and trophy road on the bottom strip.
    label, prog, remain = brawler_rank_info(p.name)
    ui_text(f'랭크 {label}', 8, 642, (170, 225, 255), SMALL)
    hud_bar((110, 646, 120, 8), prog, (88, 173, 245))
    goal = next_trophy_road_goal()
    ui_text(f'트로피 로드 {profile.get("trophies",0)}/{goal}', 240, 642, (255, 225, 140), SMALL)
    hud_bar((415, 646, 120, 8), clamp(profile.get('trophies', 0) / max(1, goal), 0, 1), (255, 195, 72))
    if remain > 0 and p.alive:
        ui_text(f'다음 랭크까지 {remain}', 545, 642, (195, 220, 255), SMALL)

def ui_result_screen(player, fs, result, mode,page=0):
    draw_result_base(player, fs, result, mode,page)
    ensure_upgrade_profile_defaults()
    data = profile['brawlers'][player.name]
    last = profile.get('_last_reward', {'xp': 0, 'coins': 0, 'road': 0, 'delta': 0, 'rank': ''})
    label, prog, remain = brawler_rank_info(player.name)
    panel = pygame.Rect(32, 577, 260, 93)
    ui_card(panel, (34, 58, 99), False, 12)
    ui_label('성장 현황', panel.x + 15, panel.y + 12, WHITE, FONT, False)
    ui_label(f'랭크  {label}', panel.x + 16, panel.y + 40, (165, 225, 255), SMALL, False)
    hud_bar((panel.x + 16, panel.y + 61, 155, 10), prog, (88, 173, 245))
    ui_label(f'다음 {remain}', panel.x + 190, panel.y + 56, WHITE, SMALL, True)
    # Use the bottom footer for reward text; keep retry/menu buttons unobstructed.
    reward_text=f"XP +{last.get('xp',0)}   ·   추가 코인 +{last.get('coins',0)}   ·   트로피 {last.get('delta',0):+d}   ·   로드 +{last.get('road',0)}"
    smooth_draw132.rect(screen,(24,45,83),(303,654,674,43),border_radius=8)
    ui_label(reward_text,640,675,WHITE,SMALL,width=650)

# --- smarter target selection and team help ---------------------------------------------------

# ===== src/ai/targeting.py =====
def get_target(bot, fighters, bears):
    # Human auto-aim stays immediate; AI decisions reuse the original 120 Hz clock.
    human=bot.human
    old=getattr(bot,'_target68',None)
    if not human and _tick68<getattr(bot,'_target_due68',-1):
        if old is None or (old.alive and old.team!=bot.team and visible_to(bot,old)):return old
    focus={}
    if not human and difficulty and active_mode not in SHOWDOWN_MODES:
        for a in fighters:
            e=getattr(a,'_target68',None)
            if a is not bot and a.alive and a.team==bot.team and e is not None:focus[e]=focus.get(e,0)+1
    def score(e):
        d=distance(bot.pos,e.pos)
        if human:
            # Auto-aim favors a reachable visible target over an enemy behind cover.
            aim=lead68(bot,e,full=True)
            obstructed=bot.name not in ('발리','더그','시리우스') and wall_blocks(bot.pos,aim,current_obstacles)
            return d+(900 if obstructed else 0)+(250 if d>bot.attack_range+getattr(e,'radius',0) else 0)+(400 if getattr(e,'invulnerable_timer',0)>0 else 0)
        if difficulty==0:return d
        value=d-clamp((1-e.hp/max(1,e.max_hp))*(180 if difficulty==2 else 125),0,180)
        if difficulty:
            if bot.name not in ('발리','더그','시리우스') and wall_blocks(bot.pos,e.pos,current_obstacles):value+=(180 if difficulty==2 else 110)
            if getattr(e,'invulnerable_timer',0)>0:value+=(550 if difficulty==2 else 250)
            if e.hp<=bot.damage*max(1,min(2,bot.ammo)):value-=(100 if difficulty==2 else 45)
            if bot.name in ('파이퍼','발리','보','스파크') and getattr(e,'attack_range',75)<110 and d<115:value+=15
            # A target under allied pressure is more valuable, but do not pile onto invulnerable targets.
            value-=min(2,focus.get(e,0))*(48 if difficulty==2 else 26)
        # Pressure vulnerable or reloading enemies when choosing a target.
        if getattr(e,'ammo',3)<=0:value-=42
        if e.hp/max(1,e.max_hp)<.20:value-=24
        if getattr(e,'super_charge',0)>=100:value-=18
        if active_mode=='젬 그랩':value-=getattr(e,'gems',0)*26
        if active_mode in ('브롤 볼','바스켓 브롤') and active_ball is not None and active_ball.owner is e:value-=180
        if active_mode in ('쇼다운','듀오 쇼다운'):value-=getattr(e,'cubes',0)*12
        return value-.18*max(0,170-d) if bot.name in ('엘 프리모','모티스','에드거','미나') else value+.12*max(0,70-d)
    target=min((e for e in (*fighters,*bears) if e.alive and e.team!=bot.team and visible_to(bot,e)),key=score,default=None)
    if not human:
        if target is not old and difficulty==0:
            bot._reaction131=_tick68+random.randint(36,66)
        bot._target68=target;bot._target_due68=_tick68+(30,8,5)[difficulty]
    return target

# Team support is a tactical component, with the existing combat AI as fallback.
class TeamSupport:
    @staticmethod
    def destination(bot,fighters,enemy,obstacles):
        if _tick68>=getattr(bot,'_support_due85',-1):
            bot._support_due85=_tick68+8;bot._support_ally85=None;bot._support_cover85=None
            if bot.name in ('포코','니타','보','스타 노바','셸리','파이퍼'):
                bot._support_ally85=min((a for a in fighters if a.alive and a.team==bot.team and a is not bot and a.hp<a.max_hp*.45),key=lambda a:bot.pos.distance_squared_to(a.pos),default=None)
            if enemy is not None and bot.name not in ('엘 프리모','모티스','에드거','미나') and (bot.ammo==0 or bot.hp<bot.max_hp*.35):
                bot._support_cover85=cover68(bot,enemy,obstacles)
        ally=bot._support_ally85;cover=bot._support_cover85
        if cover is not None and (bot.ammo==0 or bot.hp<bot.max_hp*.35):return cover
        if ally is not None and ally.alive and ally.hp<ally.max_hp*.45 and bot.pos.distance_squared_to(ally.pos)>90**2:
            if enemy is None or bot.pos.distance_squared_to(enemy.pos)>bot.attack_range**2:return ally.pos
        return None

# 8.3 presentation components: no class replacement and no combat changes.

# ===== src/ui/presentation.py =====
class LobbyPresentation:
    @staticmethod
    def draw(selected,mode,btn,buttons):
        data=profile['brawlers'][selected];mcolor,micon,mdesc=UI_MODES[mode]
        smooth_draw132.rect(screen,(15,31,72),(0,0,WIDTH,91))
        smooth_draw132.line(screen,(77,151,235),(0,89),(WIDTH,89),2)
        ui_label('ARENA',24,7,UI_GOLD,UI_TITLE,False)
        ui_label(f'BRAWLERS  {GAME_VERSION}',26,50,WHITE,UI_SMALL,False)
        for x,kind,val,col in [(335,'trophy',profile['trophies'],UI_GOLD),(555,'coin',profile['coins'],UI_GOLD),(775,'bolt',profile['points'],(242,148,255))]:
            ui_card((x,22,200,48),(36,60,111));ui_put_icon(kind,x+27,46,32,col);ui_label(f'{val:,}',x+120,46,WHITE,FONT,width=138)
        ui_card((225,104,550,411),(30,80,161),radius=20)
        screen.blit(ui_stage('blue'),(230,86))
        ui_label(ROLES[selected],500,127,(180,229,255),UI_SMALL)
        ui_label(selected,500,158,WHITE,UI_TITLE,width=510)
        bob=int(5*math.sin(pygame.time.get_ticks()/420))
        screen.blit(selected_skin_preview120(selected,270),(365,172+bob))
        rank,progress,remain=brawler_rank_info(selected)
        ui_card((330,430,340,76),(23,54,113))
        ui_put_icon('trophy',354,451,24,UI_GOLD)
        ui_label(f"{data['trophies']}  ·  {rank}  ·  LV 11",510,451,WHITE,FONT,width=285)
        hud_bar((349,474,302,10),progress,(250,190,50))
        ui_label(f'다음 랭크까지 {remain}' if remain else '최고 랭크',500,495,WHITE,SMALL)
        for y,label,kind,icon,col in [(120,'브롤러','roster','skull',(43,119,212)),(195,'맵 제작기','editor','map',(52,85,158)),(270,'내 맵 플레이','custom','map',(52,85,158)),(345,'팀 AI 설정','team','duo',(52,85,158))]:
            btn(20,y,191,62,label,kind,color=col,icon=icon)
        ui_label(f'브롤러 {len(NAMES)}/{len(NAMES)} 보유',115,427,WHITE,UI_SMALL)
        for y,label,kind,icon,col in [(120,'설정','settings','gadget',(52,85,158)),(195,'연습장','training','target',(52,85,158)),(270,SKIN_NAMES120[int(data.get('skin',0))%4],'skin','star',(52,85,158)),(345,'기어 설정','home_gears','gadget',(36,141,190))]:
            btn(789,y,191,62,label,kind,color=col,icon=icon)
        ui_label(' / '.join(g or '미장착' for g in data['gears']),884,427,WHITE,UI_SMALL,width=180)
        goal=next_trophy_road_goal();total=profile['trophies']
        ui_card((20,456,191,108),(45,75,137));ui_label('트로피 로드',115,474,UI_GOLD,FONT)
        ui_label(f'{total:,} / {goal:,}',115,506,WHITE,SMALL);hud_bar((36,531,159,10),clamp((total-(goal-50))/50,0,1),UI_GOLD)
        ui_card((789,456,191,108),(45,75,137));ui_label('전투 기록',884,474,WHITE,FONT)
        ui_label(record_text(selected),884,505,WHITE,SMALL,width=173);ui_label(f"연승 {data.get('streak',0)}  ·  XP {data.get('xp',0)}",884,537,UI_GOLD,SMALL,width=170)
        btn(228,522,264,47,GADGETS[selected][data['gadget']][0],'edit_selected',color=(39,153,78),icon='gadget',font=SMALL)
        btn(504,522,264,47,STAR_NAMES[selected][data['star']],'edit_selected',color=(186,124,32),icon='star',font=SMALL)
        ui_card((20,590,600,74),mcolor);ui_put_icon(micon,61,626,46);ui_label(mode,110,598,WHITE,UI_MED,False);ui_label(mdesc,110,631,WHITE,UI_SMALL,False,width=300)
        ui_label('모드 변경  >',551,627,WHITE,UI_SMALL);buttons.append((pygame.Rect(20,590,600,74),'modes',None))
        btn(636,590,341,74,'플레이','play',color=(230,166,24),icon='play',font=UI_TITLE)
        if mode=='보스전':btn(228,565,540,24,'난이도: '+BOSS_LEVEL_NAMES[boss_level()]+' · 클릭하여 변경','boss_difficulty',font=SMALL)
        elif mode=='빅 게임':btn(228,565,540,24,'역할: '+('거대 브롤러','일반 브롤러','무작위')[int(settings.get('big_role',0))%3],'big_role',font=SMALL)
        elif mode=='로보 럼블':ui_label('최고 기록 '+format_time(profile.get('rumble_records',{}).get('best',0)),500,577,UI_GOLD,SMALL)
        ui_label('WASD 이동 · 좌/우클릭 공격/궁극기 · E 가젯 · R 하이퍼차지 · F11 전체화면',500,686,WHITE,SMALL)

class MatchIntro:
    @staticmethod
    def draw(player,fighters,mode,remaining):
        if remaining<=.7:
            # BRAWL! on top of the actual arena, even when HUD is hidden.
            ui_label('BRAWL!',500,350,UI_GOLD,UI_HERO)
            return
        screen.fill((15,25,55))
        allies=[f for f in fighters if f.team==player.team]
        rivals=[f for f in fighters if f.team!=player.team]
        practice=mode=='연습장' or not rivals
        free=mode in ('쇼다운','듀오 쇼다운')
        smooth_draw132.polygon(screen,(32,91,178),[(0,0),(570,0),(432,700),(0,700)])
        smooth_draw132.polygon(screen,(141,43,73),[(570,0),(1000,0),(1000,700),(432,700)])
        ui_label(mode,500,49,WHITE,UI_TITLE)
        ui_label('연습 경기' if practice else '생존 경쟁' if free else '팀 대결',500,94,UI_GOLD,FONT)
        def group(actors,x,w,col,title):
            ui_label(title,x+w//2,154,WHITE,UI_MED)
            n=len(actors);columns=min(3,max(1,n));rows=max(1,math.ceil(n/columns));cw=(w-16)//columns;ch=min(150,390//rows)
            size=min(112,cw-16,ch-40)
            for i,f in enumerate(actors):
                row,j=divmod(i,columns);count=min(columns,n-row*columns)
                px=x+(w-count*cw)//2+j*cw;py=187+row*ch
                ui_card((px+3,py,cw-6,ch-8),col,f is player)
                if f.name in BRAWLERS:im=lobby_sprite(f.name,size)
                else:im=pygame.transform.smoothscale(life_portrait(f.name,True),(size,size))
                screen.blit(im,(px+(cw-size)//2,py+5));ui_label(f.name,px+cw//2,py+ch-28,WHITE,SMALL,width=cw-14)
        group(allies,20,430,(36,81,150),'나의 팀' if len(allies)>1 else '나')
        group(rivals,550,430,(126,47,73),'연습 대상' if practice else '상대 브롤러')
        ui_label('VS' if not practice else 'READY',500,353,UI_GOLD,UI_HERO,width=135)
        ui_label(f'경기 시작 {math.ceil(remaining)}',500,619,WHITE,UI_TITLE)
        hud_bar((300,652,400,12),clamp(remaining/3,0,1),UI_GOLD)

# ===== src/graphics/combat_visuals.py =====
@lru_cache(maxsize=12)
def sweep_surface(size):
    return pygame.Surface((size,size),pygame.SRCALPHA)

class CombatVisuals:
    """Render-only combat components. No damage, movement or RNG mutations."""
    @staticmethod
    def star(surface,p,r,color):
        p=pygame.Vector2(p)
        points=[p+pygame.Vector2(0,-1).rotate(i*45)*(r if i%2==0 else r*.3) for i in range(8)]
        draw134.polygon(surface,color,points)
    @staticmethod
    def comet(p,d,c,length,width,star=False):
        if not graphics_level:
            smooth_draw132.circle(screen,c,p,max(3,width));return
        p=pygame.Vector2(p);d=pygame.Vector2(d);side=pygame.Vector2(-d.y,d.x)
        dark=tuple(int(x*.40) for x in c)
        smooth_draw132.polygon(screen,dark,[p+d*width,p+side*(width+3),p-d*length,p-side*(width+3)])
        smooth_draw132.polygon(screen,c,[p+d*width*.7,p+side*width,p-d*length*.82,p-side*width])
        smooth_draw132.line(screen,(255,247,210),p-d*length*.58,p+d*width*.4,max(2,width//2))
        if star:CombatVisuals.star(screen,p,width+3,(255,253,222))
        else:smooth_draw132.circle(screen,(255,248,225),p,max(2,width//2))
    @staticmethod
    def arc_lines(p,d,r,half,c,width):
        pts=[p+d.rotate(-half+2*half*i/16)*r for i in range(17)]
        smooth_draw132.lines(screen,c,False,pts,width)
    @staticmethod
    def sweep(p,d,r,half,c,fade,metal=False):
        if r<=1:return
        fade=clamp(fade,0,1);d=pygame.Vector2(d);p=pygame.Vector2(p)
        pad=math.ceil(r+9);layer=sweep_surface(pad*2+1);layer.fill((0,0,0,0));center=pygame.Vector2(pad,pad)
        rays=[d.rotate(-half+2*half*i/24) for i in range(25)]
        outer=[center+v*r for v in rays]
        inner=[center+v*(r*(.74-.13*math.sin(math.pi*i/24))) for i,v in reversed(list(enumerate(rays)))]
        draw134.polygon(layer,(*c,round(38*fade)),[center]+outer)
        draw134.polygon(layer,(*c,round(225*fade)),outer+inner)
        draw134.lines(layer,(255,248,221,round(255*fade)),False,outer,4)
        if metal:
            v=d.rotate(-half+2*half*(1-fade));q=center+v*r*.79
            draw134.line(layer,(*c,round(230*fade)),center+v*18,q,23)
            draw134.line(layer,(255,245,214,round(255*fade)),center+v*24,q,5)
            draw134.circle(layer,(210,224,239,round(255*fade)),q,12)
        screen.blit(layer,(round(p.x)-pad,round(p.y)-pad))
    @staticmethod
    def impact(p,r,c,fade,width):
        fade=clamp(fade,0,1);u=1-fade;rr=max(1,round(r*(.45+.55*u)))
        if not graphics_level:
            smooth_draw132.circle(screen,c,p,rr,max(1,min(rr,width)));return
        color=tuple(round(v*(.4+.6*fade)) for v in c)
        smooth_draw132.circle(screen,color,p,rr,max(1,min(rr,round(width*fade+1))))
        smooth_draw132.circle(screen,(255,234,194),p,max(1,round(rr*.82)),1)
        if width>=4:
            for i in range(8):
                d=pygame.Vector2(1,0).rotate(i*45+20);q=pygame.Vector2(p)+d*rr
                smooth_draw132.line(screen,color,q-d*max(2,10*fade),q, max(1,round(3*fade)))
    @staticmethod
    def flash(p,d,c,kind,big=False):
        if graphics_level and len(current_effects)<160:current_effects.append(WeaponFlash(p,d,c,kind,big))
    @staticmethod
    def shovel_dash(p,d,c,boost=False):
        # Shovel follows the moving actor; no fixed fan or crescent is drawn.
        p=pygame.Vector2(p)+pygame.Vector2(0,-12);side=pygame.Vector2(-d.y,d.x)
        grip=p+d*9;neck=p+d*34;tip=p+d*49
        glow=(221,156,255) if boost else c
        for offset in (-9,9):
            q=p+side*offset
            smooth_draw132.line(screen,glow,q-d*38,q+d*22,3)
        smooth_draw132.line(screen,(44,30,56),grip,neck,8)
        smooth_draw132.line(screen,(173,122,78),grip,neck,4)
        blade=[neck+side*10,neck-side*10,tip-side*6,tip+d*3,tip+side*6]
        smooth_draw132.polygon(screen,(48,36,70),blade)
        smooth_draw132.polygon(screen,(204,197,231),[neck+side*7,neck-side*7,tip-side*4,tip,tip+side*4])
        smooth_draw132.line(screen,(253,239,255),tip-side*4,tip+side*4,2)
    @staticmethod
    def landing(f):
        if graphics_level and len(current_effects)<160:
            r=90 if f.name=='엘 프리모' or (f.name=='에드거' and f.star==0) or getattr(f,'piper_jump_boost',False) else 34
            current_effects.append(LandingVisual(f.pos,r,(203,134,255) if hyper_on(f) else (255,182,83),f.name=='엘 프리모'))
    @staticmethod
    def projectile(shot):
        if not graphics_level or not shot.vel.length_squared():return
        d=shot.vel.normalize();p=shot.pos;c=shot.color;n=shot.owner.name
        if n=='모티스':
            side=pygame.Vector2(-d.y,d.x);r=shot.radius;w=math.sin(pygame.time.get_ticks()*.026)*.25+.72
            smooth_draw132.polygon(screen,(109,69,173),[p-d*7,p-d*r*.9+side*r*w,p-d*r*1.2,p-d*r*.9-side*r*w])
        elif n=='니타':
            for i in range(2):CombatVisuals.arc_lines(p-d*(i*15+6),d,shot.radius*.72,75,c,4-i)
        else:
            length=24 if n=='보' or shot.color==YELLOW else 14
            smooth_draw132.line(screen,c,p-d*length,p,max(2,round(shot.radius*.55)))
    @staticmethod
    def actor(f):
        if not f.alive or not graphics_level:return
        p=f.pos;name=f.name
        if name=='파이퍼' and f.jump_timer>0:
            q=p+pygame.Vector2(0,-f.jump_height-47)
            smooth_draw132.line(screen,(236,217,193),q+(-24,0),q+(0,35),2)
            smooth_draw132.line(screen,(236,217,193),q+(24,0),q+(0,35),2)
            smooth_draw132.ellipse(screen,(252,150,190),(q.x-29,q.y-18,58,27))
            draw134.arc(screen,(255,244,229),(q.x-29,q.y-18,58,27),0,math.pi,3)
            smooth_draw132.line(screen,(255,222,238),q+(-26,0),q+(26,0),3)
        active=getattr(f,'mortis_left',0)>0 or getattr(f,'nova_dash_left',0)>0 or getattr(f,'mina_dash_left',0)>0
        if active:
            d=getattr(f,'mortis_dir',pygame.Vector2()) if name=='모티스' else getattr(f,'nova_dash_dir',pygame.Vector2()) if name=='스타 노바' else getattr(f,'mina_dash_dir',pygame.Vector2())
            if d.length_squared()>0:
                color=(184,116,255) if name=='모티스' else (255,222,105) if name=='스타 노바' else (139,239,207)
                side=pygame.Vector2(-d.y,d.x)
                for i in (-1,0,1):
                    q=p+side*i*10;smooth_draw132.line(screen,color,q-d*(22+abs(i)*9),q,3)
                if name=='모티스' and not f.mortis_bat:
                    CombatVisuals.shovel_dash(p,d,color,f.hyper_dash)
        if name in ('엘 프리모','에드거') and f.jump_timer>0:
            q=p+pygame.Vector2(0,-f.jump_height);c=(255,154,66) if name=='엘 프리모' else (201,175,251)
            for i in (-1,0,1):smooth_draw132.line(screen,c,q+(i*10,0),q+(i*14,23),3)
    @staticmethod
    def splash(p,r,kind,u):
        c=(165,255,156) if kind=='heal' else (220,155,255) if kind in ('hyper','syrup') else (255,223,111)
        for i in range(10):
            d=pygame.Vector2(1,0).rotate(i*36);q=p+d*r*(.3+.67*u)
            smooth_draw132.circle(screen,c,q,max(1,round(5*(1-u))))

class WeaponFlash(Effect):
    def __init__(self,p,d,c,kind,big):
        super().__init__(p,40 if big else 27,c,.16 if kind=='star' else .12,3);self.d=pygame.Vector2(d);self.kind=kind
    def draw(self):
        f=self.life/self.max_life;p=self.pos;d=self.d;size=max(3,round(self.radius*(.5+.5*f)))
        if self.kind=='star':CombatVisuals.star(screen,p+d*8,size,self.color);CombatVisuals.star(screen,p+d*8,size*.48,(255,255,239))
        else:
            side=pygame.Vector2(-d.y,d.x)
            smooth_draw132.polygon(screen,self.color,[p-d*4,p+side*size*.45,p+d*size,p-side*size*.45])
            smooth_draw132.line(screen,(255,252,221),p,p+d*size*.8,4)

class LandingVisual(Effect):
    def __init__(self,p,r,c,cracks):
        super().__init__(p,r,c,.42,6);self.cracks=cracks
    def draw(self):
        f=self.life/self.max_life;CombatVisuals.impact(self.pos,self.radius,self.color,f,6)
        if self.cracks:
            for i in range(7):
                d=pygame.Vector2(1,0).rotate(i*360/7);p=self.pos
                smooth_draw132.lines(screen,(91,60,48),False,[p+d*10,p+d*28,p+d.rotate(10)*45,p+d*min(self.radius,65)],3)

# ===== src/graphics/revised_art.py =====
@lru_cache(maxsize=96)
def revised_brawler_art(name,facing,step,flash,translucent):
    s=pygame.Surface((256,256),pygame.SRCALPHA);ink=(31,23,42)
    def el(r,c):hd_draw.ellipse(s,ink,r);hd_draw.ellipse(s,c,pygame.Rect(r).inflate(-2,-2))
    def rr(r,c,rad=4):hd_draw.rect(s,ink,r,border_radius=rad);hd_draw.rect(s,c,pygame.Rect(r).inflate(-2,-2),border_radius=max(1,rad-1))
    def poly(p,c):hd_draw.polygon(s,c,p);hd_draw.polygon(s,ink,p,1)
    def line(a,b,c,w=2):hd_draw.line(s,ink,a,b,w+2);hd_draw.line(s,c,a,b,w)
    def star(x,y,r,c):poly([(x+math.cos(-math.pi/2+i*math.pi/5)*r*(1 if i%2==0 else .48),y+math.sin(-math.pi/2+i*math.pi/5)*r*(1 if i%2==0 else .48)) for i in range(10)],c)
    def face(x=32,y=24,skin=(220,142,88)):
        el((x-14,y-10,28,25),skin)
        for dx in (-7,7):
            el((x+dx-5,y-4,10,10),(255,250,242));hd_draw.circle(s,ink,(x+dx+1,y+1),2)
        line((x-12,y-6),(x-4,y-8),ink,1);line((x+4,y-8),(x+12,y-6),ink,1)
    def feet(c):rr((15,48+step,15,12),c);rr((34,48-step,15,12),c)
    if name=='시리우스':
        # Blue star cloak, red tunic, teal armor and silver crescent staff.
        poly([(21,29),(43,27),(60,57),(3,57)],(39,79,158));poly([(21,31),(13,56),(5,57),(15,34)],(83,145,224))
        for x,y,r in ((12,49,4),(49,45,3),(50,55,3),(24,53,3)):star(x,y,r,(255,220,107))
        feet((36,75,109));rr((19,31,26,21),(191,45,63));rr((19,34,26,9),(55,170,169));rr((8,32,13,15),(40,144,160));rr((42,32,12,15),(45,149,161));star(32,20,24,(255,196,45));poly([(30,0),(35,13),(53,15),(37,18),(32,12)],(255,238,131))
        el((18,18,12,13),(28,25,43));el((34,18,12,13),(28,25,43));el((23,21,5,8),(220,38,58));el((36,21,5,8),(220,38,58));star(32,39,5,(250,215,99))
        line((53,18),(53,58),(156,186,206),3);el((43,5,20,21),(215,233,243));el((49,3,17,17),(39,79,158));rr((48,36,11,10),(57,160,168))
    elif name=='셸리':
        feet((66,56,98));rr((17,42,30,14),(42,49,89));rr((18,30,29,16),(123,57,170));rr((15,42,34,6),(124,77,49));rr((28,42,9,6),(231,185,69));el((5,5,31,33),(100,40,154));el((8,2,23,24),(145,64,191));el((17,4,37,30),(110,44,169));face(34,24,(229,159,101));poly([(18,13),(24,5),(45,5),(54,16),(39,13),(31,18),(28,13)],(145,65,192));poly([(18,31),(43,30),(42,37),(32,41),(20,36)],(252,203,59));rr((7,33,14,15),(230,161,102));rr((6,40,14,9),(245,239,222));line((8,42),(17,45),(201,190,188),1);rr((43,31,13,14),(222,145,95));rr((40,25,22,11),(73,81,106));rr((48,23,14,5),(147,161,176));rr((54,24,9,14),(104,119,136));el((57,27,6,6),(32,30,45))
    elif name=='더그':
        feet((60,131,177));rr((18,44,28,13),(55,139,195));rr((15,29,34,20),(244,191,45));rr((27,30,9,18),(244,137,49));line((31,33),(31,45),(69,67,87),2);el((5,30,15,14),(231,91,154));el((44,31,14,15),(231,91,154));poly([(15,48),(5,47),(3,40),(12,43),(19,42)],(224,83,145));el((10,5,43,31),(233,88,157));el((18,19,37,19),(245,132,184));el((20,23,31,11),(83,35,66));poly([(22,24),(49,24),(45,29),(26,29)],(255,244,224));el((21,11,10,11),(255,250,244));el((37,11,10,11),(255,250,244));el((25,14,4,6),ink);el((40,14,4,6),ink);el((11,1,40,13),(49,178,166));rr((10,7,39,5),(225,72,77));poly([(29,9),(58,10),(54,16),(27,14)],(42,165,157));el((50,32,13,8),(245,187,89));rr((51,33,11,4),(190,61,42));line((52,34),(60,34),(255,220,58),1)
    elif name=='니타':
        feet((112,64,49));rr((18,32,28,20),(151,39,49));poly([(15,42),(49,42),(44,54),(32,50),(20,54)],(222,62,51));el((8,2,17,17),(197,47,48));el((39,2,17,17),(197,47,48));el((5,6,54,34),(206,52,49));face(32,29);el((20,10,24,14),(239,181,117));el((27,10,10,7),ink);poly([(20,20),(26,20),(24,26)],(255,241,211));poly([(38,20),(44,20),(40,26)],(255,241,211));line((11,15),(17,21),ink,2);line((11,21),(17,15),ink,2);line((47,15),(53,21),ink,2);line((47,21),(53,15),ink,2)
        for x in (10,43):el((x,34,13,14),(148,47,45));el((x+3,37,7,7),(238,176,114))
        star(32,40,5,(255,205,88));line((20,32),(24,33),(187,49,43));line((40,33),(44,32),(187,49,43))
    elif name=='미나':
        feet((57,180,149));rr((15,43,17,13),(248,232,204));rr((32,43,17,13),(248,232,204));rr((19,31,26,13),(246,189,29));rr((7,32,15,9),(238,179,27));rr((42,32,15,9),(238,179,27));rr((4,33,9,10),(36,176,139));rr((51,33,9,10),(36,176,139));el((11,11,42,29),(39,35,52));face(32,24,(188,111,74));rr((11,2,42,16),(116,53,201),7);poly([(20,8),(20,5),(26,8),(32,5),(38,8),(44,5),(44,12),(20,12)],(255,209,45));el((15,29,10,13),(39,35,52));el((39,29,10,13),(39,35,52));rr((18,41,28,5),(215,47,129));poly([(35,43),(44,43),(43,56),(37,53)],(219,43,128));line((29,26),(35,26),(255,222,186),2)
    elif name=='보':
        feet((104,61,43));rr((17,30,30,21),(152,45,52));rr((7,31,13,15),(213,132,69));rr((44,31,12,15),(213,132,69));face(32,26);poly([(9,19),(4,5),(17,9),(22,0),(31,6),(42,0),(54,10),(55,22)],(242,229,211));el((20,5,30,18),(247,235,213));poly([(43,10),(59,14),(54,25),(45,20)],(255,183,37));line((27,11),(36,9),ink,2);line((13,30),(23,32),(244,221,191),4);line((41,32),(48,30),(244,221,191),4);star(32,36,6,(248,186,38));line((16,46),(8,24),(125,74,44),3);line((8,25),(4,21),(225,65,51),4);hd_draw.arc(s,ink,(43,18,19,35),-1.5,1.5,4);hd_draw.arc(s,(193,123,52),(44,18,17,35),-1.5,1.5,2);line((53,19),(53,52),(246,228,189),1)
    elif name=='체스터':
        purple=(76,44,133);teal=(33,164,169);pink=(235,65,133);gold=(255,213,69);skin=(242,178,124)
        # Thin legs, narrow waist, long arms; all geometry remains cosmetic.
        line((28,44),(24,56+step),purple,4);line((35,44),(39,56-step),purple,4)
        rr((19,54+step,11,5),pink,3);rr((35,54-step,11,5),pink,3)
        poly([(25,30),(39,30),(37,46),(32,48),(27,46)],purple)
        line((24,33),(19,39),purple,4);line((19,39),(15,45),purple,3)
        line((40,33),(45,38),purple,4);line((45,38),(49,43),purple,3)
        el((11,42,8,8),skin);el((46,40,8,8),skin)
        poly([(24,29),(16,32),(23,37),(30,33),(34,33),(41,37),(48,32),(40,29)],teal)
        star(32,38,5,gold);line((29,45),(36,45),gold,1)
        el((20,13,24,20),skin)
        # angular fringe, raised eyebrow and crooked grin
        poly([(20,18),(19,11),(27,7),(40,11),(44,20),(37,16),(31,23),(29,15),(23,22)],pink)
        el((23,20,8,7),(255,247,232));el((34,20,8,7),(255,247,232))
        hd_draw.circle(s,ink,(28,23),2);hd_draw.circle(s,ink,(39,22),2)
        line((23,19),(30,17),ink,1);line((35,18),(41,19),ink,1)
        poly([(26,28),(39,26),(36,30),(29,31)],ink);line((28,28),(36,27),(255,244,223),1)
        # long drooping two-point jester cap
        poly([(19,13),(14,5),(7,6),(3,16),(4,26),(9,25),(12,15),(20,18),(32,10),(43,18),(51,15),(54,25),(60,26),(61,16),(56,6),(48,5),(44,12),(36,3),(27,3)],teal)
        line((13,8),(9,15),(107,223,207),1);line((50,8),(56,15),(107,223,207),1)
        for x in (7,57):
            el((x-4,24,8,8),gold);rr((x-2,30,4,3),gold,1)
            hd_draw.circle(s,ink,(x-1.5,28),1);hd_draw.circle(s,ink,(x+1.5,28),1)
        star(32,10,3,gold)
    if facing<0:s=pygame.transform.flip(s,True,False)
    if flash:s.fill((65,65,65,0),special_flags=pygame.BLEND_RGBA_ADD)
    if translucent:s.set_alpha(170)
    return s

def draw_shadow_unit(f):
    p=f.pos;h=lift_height(f) if f.lift_timer>0 else f.jump_height+(f.float_status.height if is_floating(f) else 0)
    name='메그 본체' if f.name=='메그' and not f.meg_mech else f.name
    boosted=getattr(f,"shadow_hyper",f.shadow_hp_scale>.6)
    ticks=pygame.time.get_ticks();phase=(ticks//80)%12
    img=shadow_art(name,1 if f.facing5.x>=0 else -1,round(math.sin(ticks*.018)*2) if f.velocity5.length_squared()>1 else 0,boosted)
    center=(round(p.x),round(p.y-h-10))
    if boosted:
        aura=shadow_aura(phase);screen.blit(aura,aura.get_rect(center=center))
        smooth_draw132.ellipse(screen,(176,85,250),(p.x-27,p.y+1,54,17),3)
    else:smooth_draw132.ellipse(screen,(65,60,78),(p.x-21,p.y+3,42,13),2)
    screen.blit(img,img.get_rect(center=center))
    draw_health_bar(p.x,p.y-h-(57 if boosted else 48),f.hp,f.max_hp,56 if boosted else 46,actor_health_color(f))
    draw_text(('하이퍼 그림자 ' if boosted else '그림자 ')+f.name,p.x,p.y-h+(34 if boosted else 27),(230,167,255) if boosted else (188,184,203),SMALL,True)

@lru_cache(maxsize=12)
def shadow_aura(phase):
    # Cached aura frames: no per-actor surface allocation or per-pixel work.
    layer=pygame.Surface((110,110),pygame.SRCALPHA);c=pygame.Vector2(55,55)
    pulse=math.sin(phase*math.tau/12)
    for radius,alpha in ((49,18),(44,30),(39,48)):
        draw134.circle(layer,(155,62,250,alpha),c,round(radius+pulse*2),5)
    draw134.circle(layer,(210,125,255,155),c,round(41+pulse*2),2)
    for i in range(6):
        q=c+pygame.Vector2(43+4*(i%2),0).rotate(i*60+phase*30)
        CombatVisuals.star(layer,q,4,(235,178,255,205))
    return layer

@lru_cache(maxsize=320)
def shadow_art(name,facing,step,boost):
    img=character_sprite(name,facing,step,False,False).copy()
    if boost:
        img=purple_tint(img);img=pygame.transform.smoothscale(img,(80,80))
        img.fill((29,4,42,0),special_flags=pygame.BLEND_RGBA_ADD)
    else:img.fill((83,83,105,255),special_flags=pygame.BLEND_RGBA_MULT)
    return img


# --- 9.5: shared special-mode rules, world sizing and PvE actors -----------------

# ===== src/modes/special_shared.py =====
BASE_ARENA = (35,65,930,600)
def raid_stage(elapsed,level):
    return max(i for i,t in enumerate(BOSS_STAGE_TIMES) if elapsed>=t and level>=BOSS_STAGE_UNLOCK[i])

def boss_level():
    try:return int(clamp(int(settings.get('boss_level',0)),0,len(BOSS_HP)-1))
    except (ValueError,TypeError):return 0

def format_time(seconds):
    cs=round(max(0,float(seconds))*100);return f'{cs//6000:02d}:{cs%6000//100:02d}.{cs%100:02d}'


def charge_scale(f):return BIG_CHARGE if getattr(f,'big_brawler',False) else 1.
def recovery_scale(f):return BIG_RECOVERY if getattr(f,'big_brawler',False) else 1.
def summon_scale(f):return BIG_SUMMON if getattr(f,'big_brawler',False) else 1.
def boss_damage_scale(f):return BIG_DAMAGE if getattr(f,'big_brawler',False) else 1.
def cube_drop_count(count):return max(1,(max(0,int(count))+1)//2)
def cube_damage_scale(f):return 1+CUBE_DAMAGE*getattr(f,'cubes',0) if active_mode in CUBE_MODES else 1.
def grant_showdown_cube(f):
    f.cubes+=1;f.max_hp+=CUBE_HP;f.hp+=CUBE_HP;f.damage=f.base_damage
    add_popup(f.pos,f'+{CUBE_HP} HP',(100,255,130))
def attack_scale(f):return shadow_scale(f)*boss_damage_scale(f)*cube_damage_scale(f)
def big_health(base,extra=0):return base*BIG_HP_MULT+BIG_HP_BONUS+extra
def knockback_scale(f):return BIG_KNOCKBACK if getattr(f,'big_brawler',False) else 1.
def slow_scale(f,factor):return 1-(1-factor)*BIG_SLOW_REMAIN if getattr(f,'big_brawler',False) else factor

# ===== src/core/special_world.py =====
def configure_world(mode):
    global world_surface,effect_layer,field_surface,camera_rect
    dims=MAP_SIZES.get(mode)
    bounds=pygame.Rect(35,65,dims[0]*TILE,dims[1]*TILE) if dims else pygame.Rect(BASE_ARENA)
    size=(bounds.right+35,bounds.bottom+35) if dims else (WIDTH,HEIGHT)
    if ARENA==bounds and world_surface.get_size()==size:return
    ARENA.update(bounds);world_surface=NativeSurface134(size);effect_layer=NativeSurface134(size,pygame.SRCALPHA)
    camera_rect=pygame.Rect(0,0,min(WIDTH,size[0]),min(HEIGHT,size[1]))
    navigation_grid.cache_clear();nav_edge_clear72.cache_clear();nav_geometry_index.cache_clear();storm_view_buffer.cache_clear()
    rebuild_field_surface82()

def special_cells(mode):
    w,h=MAP_SIZES[mode];cells={}
    # Keep spawn edges, safe and centre clear; symmetric open corridors.
    def block(x,y,n,m,k):
        for a in range(x,x+n):
            for b in range(y,y+m):
                if 2<=a<w-2 and 2<=b<h-2:cells[a,b]=k
    if mode=='바스켓 브롤':
        for x,y in ((7,3),(13,3),(7,13),(13,13)):
            block(x,y,1,1,'wall')
        for x,y in ((7,5),(12,10)):block(x,y,2,2,'bush')
    elif mode in ('하이스트','빅 게임'):
        for x,y in ((3,9),(15,9),(3,22),(15,22),(8,13),(10,19)):
            block(x,y,3,1,'wall')
        for x,y in ((3,13),(15,17),(7,8),(10,24)):block(x,y,3,2,'bush')
    else:
        # Large maps deliberately have limited obstacles and wide travel lanes.
        for x in (w//4,3*w//4):
            for y in (h//4,h//2,3*h//4):
                block(x-2,y-1,4,2,'wall');block(x-3,y+4,3,2,'bush')
        for y in (h//4,3*h//4):block(w//2-2,y,4,1,'wall')
    return [(x,y,k) for (x,y),k in cells.items()]

def safe_object(team,pos,hp,phases=False):
    o=dict(pos=pygame.Vector2(pos),hp=hp,team=team,r=30,shield=0.,square=True)
    o["rect"]=pygame.Rect(o["pos"].x-30,o["pos"].y-30,60,60)
    if phases:o.update(phase=0,pulse=False)
    return o

def objective_entry(a,b,o,r):
    if o.get('square'):
        return swept_circle_rect(a,b,r,o["rect"])
    return segment_circle_entry(a,b,o['pos'].x,o['pos'].y,o['r']+r)

def objective_area_contains(p,r,o):
    return circle_rect_overlap(p,r,o["rect"],True) if o.get("square") else area_contains(p,r,o["pos"],o["r"])

def mode_spawn(mode,team,index=0):
    a=ARENA;offset=(index%3-1)*65
    if mode=='하이스트':return pygame.Vector2(a.centerx+offset,a.bottom-55 if team==0 else a.top+55)
    if mode=='빅 게임':return pygame.Vector2(a.centerx+(index-2)*90 if team==0 else a.centerx,a.bottom-85 if team==0 else a.top+110)
    if mode=='바스켓 브롤':return pygame.Vector2(a.left+100 if team==0 else a.right-100,a.centery+offset)
    if mode=='로보 럼블':return pygame.Vector2(a.centerx+offset,a.centery+105)
    if mode=='보스전':return pygame.Vector2(a.centerx+offset,a.bottom-200)
    return pygame.Vector2(a.left+50 if team==0 else a.right-50,a.centery+offset)

def make_big(f):
    f.big_brawler=True;f.max_hp=big_health(BRAWLERS[f.name]["hp"],f.max_hp-BRAWLERS[f.name]["hp"]);f.hp=f.max_hp;f.radius*=2
    if f.name=='메그':f.meg_saved_hp=big_health(4800)
    return f

def create_special_teams(mode,brawler,gadget,obstacles):
    fighters=[];used={brawler};player=None
    def add(team,index,name,human=False):
        p=mode_spawn(mode,team,index);q=find_free_position(p,ACTOR_MOVE_RADIUS,obstacles,fighters,None,180)
        q=p if q is None else q
        f=create_fighter(q.x,q.y,team,name,human);f.spawn_index=index;f.gadget_choice=gadget if human else random.randrange(2)
        if mode=='빅 게임' and team==1:make_big(f)
        fighters.append(f);return f
    def bot_name(side,i,ban_side=None,required=False):
        config_mode=mode if mode in NEW_MODES else None
        count=len(team_slots70(side,config_mode))
        return team_bot_name(side,i,used,count,config_mode,ban_side,required)
    if mode=='빅 게임':
        try:role=int(settings.get('big_role',0))%3
        except (ValueError,TypeError):role=0
        giant=role==0 or (role==2 and random.randrange(6)==0)
        if giant:player=add(1,0,brawler,True)
        else:player=add(0,0,brawler,True);add(1,0,bot_name('big_boss',0,'enemy',True))
        for i in range(0 if giant else 1,5):
            # Hunters 1-4 are AI configurations when the human is on the hunter team.
            slot=i if giant else i-1
            add(0,i,bot_name('big_hunters',slot,'enemy' if giant else 'ally',True))
    else:
        player=add(0,1,brawler,True)
        for i in (0,2):
            n=bot_name('ally',i//2,required=mode in PVE_MODES)
            if n is not None:add(0,i,n)
        if mode not in PVE_MODES:
            for i in range(3):
                n=bot_name('enemy',i)
                if n is not None:add(1,i,n)
    return fighters,player

# ===== src/components/respawn.py =====
def respawn_point(ctx,f):
    origin=ctx.training_spawn if ctx.mode=='연습장' and f is ctx.player else mode_spawn(ctx.mode,f.team,getattr(f,'spawn_index',1))
    p=find_free_position(origin,movement_radius(f),ctx.obstacles,None,None,180)
    return origin if p is None else p

def reset_respawn_motion(f):
    reset_storm_damage126(f);f._shield_source126=None
    reset_spark_state(f)
    clear_candy_status(f)
    f.velocity5.update(0,0);f._actual_vel68=pygame.Vector2();f._prev68=f.pos.copy()
    f.ai_path.clear();f.ai_path_timer=0.;f._direct_due68=-1;f._target_due68=-1
    f._target68=None;f.last_visible_enemy=None;f.search_goal=None;f.search_timer=0.
    f._flee_goal68=None;f._flee_until68=-1;f._flee_probe68=None;f._flee_exit68=False;f._flee_history68=deque(maxlen=5);f._candy_escape_cache68=None;f._tactic_shots68=();f._hazard_side125=0
    f._storm_steering=False;f.retreating=False;f._retreat68=False;f._dodge68=None;f._cover68=None;f._tactic_due68=-1;f._support_due85=-1;f.slow_timer=0.;f.slow_factor=0.45
    f.ai_goal=f.pos.copy();f.reveal=0.;f.gear_reveal.clear()
    f.burn_timer=0.;f.burn_tick_timer=0.;f.burn_source=None
    f.root_timer=0.;f.lift_timer=0.;f.silence_timer=0.;f.knockback_timer=0.
    f.rush=0.;f.deflect=0.;f.mortis_left=0.;f.mortis_bat=False
    if hasattr(f,'mortis_hits'):f.mortis_hits.clear();f.mortis_idle=0.

def rebuild_actor(f,spawn):
    f.pos=spawn.copy();f.alive=True;f.hp=f.max_hp;f.ammo=ammo_capacity(f);f.reload_timer=0.;f.attack_cooldown=0.
    f.heal_delay=0.;f.stun_timer=0.;f.el_combo_hits=0;f.bo_shots.clear();f.dash_damage=0.;f.dash_timer=0.;f.shield_timer=0.
    f.burn_timer=0.;f.knockback_timer=0.;f.jump_timer=0.;f.jump_height=0.;f.jump_landing_pending=False
    reset_poco_status(f);reset_new_state(f);reset_respawn_motion(f);f.revive_status.clear();f.hp=f.max_hp
    f.rebuild_timer=REBUILD_TIME;f.invulnerable_timer=REBUILD_TIME+RESPAWN_PROTECTION;f.respawn_protection=f.invulnerable_timer;f._prev68=f.pos.copy()

# ===== src/graphics/rebuild.py =====
@lru_cache(maxsize=128)
def big_sprite(sprite):return native_scale134(native_image134(sprite),(sprite.get_width()*2,sprite.get_height()*2))

def blit_fighter_sprite(f,sprite,p,y_offset):
    skin=int(profile['brawlers'].get(f.name,{}).get('skin',0))%4 if f.human and not is_shadow(f) else 0
    if skin and not hyper_on(f):sprite=skin_art120(sprite,skin)
    if graphics_level and not f.jump_height:
        now=pygame.time.get_ticks();left=getattr(f,'anim_until',0)-now
        if left>0:
            recoil=max(0.,min(1.,(left-100)/150.))* (5 if getattr(f,'anim_super',False) else 3)
            d=getattr(f,'anim_dir',pygame.Vector2());p=(p[0]-round(d.x*recoil),p[1]-round(d.y*recoil))
    if getattr(f,'big_brawler',False):
        sprite=big_sprite(sprite);screen.blit(sprite,(p[0]-64,p[1]-y_offset*2))
    else:screen.blit(sprite,(p[0]-32,p[1]-y_offset))

def draw_rebuild(f):
    t=clamp(1-f.rebuild_timer/REBUILD_TIME,0,1);p=f.pos;rad=f.radius+14
    smooth_draw132.ellipse(screen,(75,192,240),(p.x-rad,p.y-13,2*rad,26),3)
    smooth_draw132.circle(screen,(160,237,255),p,rad+5,2)
    art=character_sprite(f.name,1,0,False,False).copy();art.set_alpha(round(60+195*t))
    h=max(1,round(art.get_height()*t));screen.blit(art,(p.x-art.get_width()/2,p.y+18-h),(0,art.get_height()-h,art.get_width(),h))
    for i in range(10):
        q=p+pygame.Vector2(rad*(1-t)+5,0).rotate(i*36+t*240);smooth_draw132.circle(screen,(175,239,255),q,2)
    draw134.arc(screen,(226,252,255),(p.x-rad,p.y-rad,2*rad,2*rad),0,math.tau*t,3)

# ===== src/modes/basket_brawl.py =====
class BasketBall(Ball):
    """Fixed-range manual shots; one trajectory for rendering, physics and bot aiming."""
    def __init__(self):
        super().__init__();self.radius=BASKET_RADIUS;self.flight=0.;self.duration=0.;self.height=0.;self.elapsed=0.;self.points=0;self.scoring_team=None
        self.start=self.pos.copy();self.end=self.pos.copy();self.update_rims()
    @staticmethod
    def travel():return max(1.,ARENA.height/2-55)*BASKET_TRAVEL_SCALE
    @classmethod
    def rim_at(cls,team,elapsed):
        travel=cls.travel();wave=math.sin(elapsed*BASKET_RIM_SPEED/travel)
        return pygame.Vector2(ARENA.left+30 if team==0 else ARENA.right-30,ARENA.centery+travel*wave*(1 if team==0 else -1))
    def update_rims(self):self.rims=[self.rim_at(team,self.elapsed) for team in (0,1)]
    @staticmethod
    def shot_spec(boosted):return (BASKET_SUPER_RANGE,BASKET_SUPER_TIME) if boosted else (BASKET_RANGE,BASKET_TIME)
    @staticmethod
    def altitude(t):return 4*BASKET_PEAK*t*(1-t)
    @classmethod
    def crossing(cls):return (1+math.sqrt(1-BASKET_RIM_HEIGHT/BASKET_PEAK))/2
    @classmethod
    def project(cls,start,end,t):return start.lerp(end,t)-pygame.Vector2(0,cls.altitude(t))
    def goal_reached(self):return self.scoring_team is not None
    def kick(self,f,target,boosted=False):
        if self.owner is not f or blocked63(f) or f.rebuild_timer>0 or f.knockback_timer>0:return
        if not boosted and f.ammo<1:return
        if boosted and f.super_charge<100:return
        reach,self.duration=self.shot_spec(boosted)
        self.start=f.pos.copy();self.pos=self.start.copy();self.end=self.start+direction(f.pos,target)*reach;self.flight=self.duration
        self.height=0.;self.owner=None;self.last_kicker=f;self.pickup_lock=.3;self.vel.update(0,0)
        if not boosted:f.ammo-=1
        else:f.super_charge=0.
        center=pygame.Vector2(self.rims[1-f.team].x,ARENA.centery)
        self.points=3 if f.pos.distance_to(center)>BASKET_THREE_POINT else 2
    def update(self,fighters,dt,obstacles):
        previous_time=self.elapsed;self.elapsed+=dt;self.update_rims()
        if self.owner is not None:
            f=self.owner
            if not f.alive or f.knockback_timer>0 or f.jump_timer>0 or is_floating(f):self.owner=None
            else:self.pos=f.pos+pygame.Vector2(12,-8);return
        if self.flight>0:
            old_t=1-self.flight/self.duration;self.flight=max(0.,self.flight-dt);t=1-self.flight/self.duration
            self.pos=self.start.lerp(self.end,t);self.height=self.altitude(t);cross=self.crossing()
            if old_t<cross<=t:
                hit=self.start.lerp(self.end,cross);team=self.last_kicker.team if self.last_kicker else 0
                rim=self.rim_at(1-team,previous_time+(cross-old_t)*self.duration);dist=hit.distance_to(rim)
                if dist<=BASKET_SCORE_RADIUS:self.scoring_team=team;return
                if dist<=BASKET_BOUNCE_RADIUS:
                    self.end=clamp_actor(self.pos+direction(rim,self.pos)*30,self.radius);self.flight=0.
            if self.flight>0:return
            self.height=0.;self.pos=recover_actor_position(self.end,self.radius,obstacles);self.pickup_lock=.25
        self.pickup_lock=max(0.,self.pickup_lock-dt)
        for f in fighters:
            if f.alive and not f.rebuild_timer and not is_floating(f) and f.jump_timer<=0 and (f is not self.last_kicker or self.pickup_lock<=0) and f.pos.distance_squared_to(self.pos)<(f.radius+self.radius+5)**2:
                self.owner=f;break
    def draw_preview(self,origin,heading,boosted):
        reach,_=self.shot_spec(boosted);end=origin+heading*reach;color=YELLOW if boosted else WHITE
        points=[self.project(origin,end,i/24) for i in range(25)]
        smooth_draw132.lines(screen,(65,60,58),False,points,5);smooth_draw132.lines(screen,color,False,points,2)
        for q in points[::4]:smooth_draw132.circle(screen,color,q,3)
        smooth_draw132.circle(screen,color,self.project(origin,end,self.crossing()),5,2)
        # The marker is geometric only: no rim targeting, prediction of scoring, or correction.
        smooth_draw132.circle(screen,color,end,7,1)
    def draw(self):
        p=self.pos;r=self.radius;q=p-pygame.Vector2(0,self.height)
        smooth_draw132.ellipse(screen,(73,59,43),(p.x-r,p.y-4,2*r,8))
        smooth_draw132.circle(screen,(245,143,39),q,r);smooth_draw132.circle(screen,(100,55,29),q,r,2)
        for v in (pygame.Vector2(r-1,0),pygame.Vector2(0,r-1)):smooth_draw132.line(screen,(100,55,29),q-v,q+v,2)
    @classmethod
    def draw_static_court(cls):
        a=ARENA;smooth_draw132.line(screen,WHITE,(a.centerx,a.top),(a.centerx,a.bottom),2);smooth_draw132.circle(screen,WHITE,a.center,55,2)
        for x in (a.left+30,a.right-30):
            smooth_draw132.circle(screen,(235,223,187),(x,a.centery),BASKET_THREE_POINT,2)
            travel=cls.travel();smooth_draw132.line(screen,(225,215,202),(x,a.centery-travel),(x,a.centery+travel),2)
    def draw_court(self):
        for p in self.rims:
            q=p-pygame.Vector2(0,BASKET_RIM_HEIGHT);r=BASKET_SCORE_RADIUS+3
            smooth_draw132.line(screen,(115,99,84),p,q,3)
            smooth_draw132.ellipse(screen,(232,235,242),(q.x-r-2,q.y-r+2,2*r+4,2*r-4),3)
            smooth_draw132.circle(screen,(248,125,50),q,r,4)

def basket_ai(ctx,bot,dt):
    ball=ctx.ball
    if ball.owner is bot:
        boosted=bot.super_charge>=100;reach,dur=ball.shot_spec(boosted);cross=ball.crossing()
        future=ball.rim_at(1-bot.team,ball.elapsed+dur*cross)
        if abs(bot.pos.distance_to(future)-reach*cross)<BASKET_SCORE_RADIUS and (boosted or bot.ammo>=1) and (difficulty!=0 or random.random()<dt*2):ball.kick(bot,future,boosted)
        else:bot_move_toward(bot,future+pygame.Vector2(-reach*cross if bot.team==0 else reach*cross,0),dt,ctx.obstacles)
    elif ball.owner is None:bot_move_toward(bot,ball.pos,dt,ctx.obstacles)
    else:update_ai(bot,ctx.fighters,ctx.bears,dt,ctx.obstacles,ctx.projectiles)

# ===== src/robots/robot.py =====
class RobotBullet:
    def __init__(self,owner,heading,damage,reach,speed=400,wall_mode=0):
        self.owner=owner;self.team=owner.team;self.pos=owner.pos.copy();self.vel=heading*speed;self.life=reach/speed;self.damage=damage;self.wall_mode=wall_mode;self.radius=7;self.pierce=False;self.color=(255,142,65)
    def update(self,dt,obstacles,fighters,bears):
        step=min(dt,self.life);self.life-=step;a=self.pos.copy();b=a+self.vel*step
        wall_t,wall=first_wall_hit(a,b,self.radius,obstacles) if self.wall_mode!=2 else (None,None)
        limit=wall_t if wall_t is not None else 2.;hit=None
        for f in (*fighters,*bears,*enemy_devices(self.team)):
            if f.alive and f.team!=self.team:
                t=segment_circle_entry(a,b,f.pos.x,f.pos.y,f.radius+self.radius)
                if t is not None and t<limit:hit=f;limit=t
        for o in active_objectives:
            if o.get('hp',0)>0 and o['team']!=self.team:
                t=objective_entry(a,b,o,self.radius)
                if t is not None and t<limit:hit=o;limit=t
        if hit is not None:
            self.pos=a.lerp(b,limit)
            if isinstance(hit,dict):damage_objective(hit,self.damage)
            else:hit.hurt(self.damage,self.owner)
            add_effect(self.pos,22,self.color,.2,3);return False
        if wall is not None:
            if self.wall_mode==1 and wall.kind=='wall':obstacles.remove(wall);debris(wall.rect.center)
            return False
        self.pos=b;return self.life>1e-8 and ARENA.collidepoint(b)
    def draw(self):
        smooth_draw132.line(screen,self.color,self.pos-self.vel.normalize()*15,self.pos,6);smooth_draw132.circle(screen,(255,231,160),self.pos,5)

def tick_robot_with_budget(bot,ctx,dt):
    global _ai_running68
    _ai_running68=True
    try:bot.tick_pve(ctx,dt)
    finally:_ai_running68=False

class PVERobot(TrainingRobot):
    """Shares Fighter hit/charge/CC interfaces without training reset or healing."""
    def __init__(self,pos,kind,tier=0,support=False,raid_level=None):
        super().__init__(*pos);self.pve_robot=True;self.kind=kind;self.tier=tier;self.support=support;self.raid_level=raid_level;self.name=ROBOT_NAMES[kind] if raid_level is None else '거대 보스'
        self.max_hp=self.hp=BOSS_HP[raid_level] if raid_level is not None else (SUPPORT_HP if support else ROBOT_HP)[kind][tier]
        self.damage=ROBOT_DAMAGE[kind][min(tier,2) if kind==3 else tier];self.speed=(60,75,90,60)[kind]+(5 if support else 0)
        self.radius=(18,16,13,38)[kind] if raid_level is None else 48
        self.attack_range=(60 if tier==3 else 50.1) if kind in (0,2) else 270 if kind==1 else 69.9
        self.attack_cooldown=0.;self.age=0.;self.special_cd=3.;self.pattern=None;self.pattern_time=0.;self.pattern_heading=pygame.Vector2(1,0);self.pattern_index=0;self.special_index=0;self.dash_remaining=0.;self.dash_hits=set();self.stage=0;self.drop_count=0;self.reveal=999.
        self.color=ROBOT_COLORS[tier]
    def charge_super(self,amount):pass
    def hurt(self,damage,attacker=None):
        actual=Fighter.hurt(self,damage,attacker)
        if self.raid_level is not None and self.raid_level>=4:
            n=int((self.max_hp-self.hp)//40000)
            for _ in range(max(0,n-self.drop_count)):
                q=find_free_position(self.pos+pygame.Vector2(self.radius+24,0).rotate(random.randrange(360)),10,current_obstacles)
                active_cubes.append(PowerCube(q if q is not None else self.pos))
            self.drop_count=n
        return actual
    def tick_pve(self,ctx,dt):
        self.age+=dt;self.tick_target(dt);self.attack_cooldown=max(0.,self.attack_cooldown-dt);self.special_cd=max(0.,self.special_cd-dt)
        if not self.alive or self.stun_timer>0 or self.knockback_timer>0 or self.lift_timer>0 or is_floating(self):return
        self.reveal=999.
        safe=ctx.objectives[0] if ctx.mode=='로보 럼블' else None
        rush=ctx.mode=='로보 럼블' and self.kind!=3 and self.age>=40
        targets=[f for f in (*ctx.fighters,*ctx.bears) if f.alive and f.team!=self.team and not getattr(f,'rebuild_timer',0)]
        target=min(targets,key=lambda f:self.pos.distance_squared_to(f.pos),default=None)
        if safe is not None and (rush or target is None or self.pos.distance_to(target.pos)>max(self.attack_range+45,180)):
            target=None;goal=safe['pos'];target_r=safe['r']
        elif target is not None:goal=target.pos;target_r=target.radius
        else:return
        self.facing5=direction(self.pos,goal);dist=self.pos.distance_to(goal);reach=self.attack_range+target_r
        if self.raid_level is not None:
            stage=raid_stage(ctx.elapsed,self.raid_level)
            if stage!=self.stage:
                self.stage=stage;self.color=ROBOT_COLORS[stage];ctx.extra_rules.announce(f'{BOSS_STAGE_NAMES[stage]} 보스!',self.color);self.pattern=None;self.special_cd=1.
            self.speed=BOSS_SPEED[self.stage];self.damage=BOSS_PUNCH[self.stage]
            if getattr(self,'spark_root_left',0)<=0 and self.tick_pattern(ctx,dt,target):return
            if target is not None and self.special_cd<=0 and dist<440 and getattr(self,'spark_root_left',0)<=0:
                choices=['sweep'] if stage<4 else []
                if self.raid_level>=1 and stage<4:choices.append('charge')
                if self.raid_level>=3:choices.append('lob')
                if choices:
                    self.pattern=choices[self.special_index%len(choices)];self.special_index+=1;self.pattern_heading=direction(self.pos,goal);self.pattern_time=1.;self.pattern_index=0;self.dash_hits.clear()
                    if self.pattern=='lob':
                        ctx.projectiles.append(BossLob(self,goal.copy(),self.stage));self.pattern=None;self.special_cd=4.;return
                    add_effect(self.pos,80,self.color,1.,3);return
        elif self.kind==3 and target is not None and self.special_cd<=0 and dist<=(320.1 if self.tier==2 else 399.9) and not wall_blocks(self.pos,goal,ctx.obstacles):
            self.pattern_heading=direction(self.pos,goal)
            for i in range(6):ctx.projectiles.append(RobotBullet(self,self.pattern_heading.rotate(-35+i*14),900,320.1 if self.tier==2 else 399.9,400,1))
            self.special_cd=5.;return
        blocked=wall_blocks(self.pos,goal,ctx.obstacles)
        if dist<=reach and not blocked:
            if self.attack_cooldown<=1e-8:
                self.attack_cooldown=(.4,1.4,.6,.4)[self.kind]
                if self.kind==1:ctx.projectiles.append(RobotBullet(self,self.facing5,self.damage,270,450))
                elif target is not None:target.hurt(self.damage,self);add_effect(target.pos,18,self.color,.15,3)
                elif safe is not None:damage_objective(safe,self.damage);add_effect(goal,30,self.color,.18,3)
        elif self.root_timer<=0:
            base=self.speed;self.speed*=1.3 if ctx.mode=='로보 럼블' and self.kind!=3 and self.age>=25 else 1.
            bot_move_toward(self,goal,dt,ctx.obstacles);self.speed=base
    def tick_pattern(self,ctx,dt,target):
        if self.pattern is None:return False
        self.pattern_time-=dt
        if self.pattern=='sweep':
            if self.pattern_time>0:return True
            n=BOSS_ROCKET_COUNT[self.stage]
            if self.pattern_index<n:
                angle=-60+120*self.pattern_index/max(1,n-1);self.pattern_index+=1
                ctx.projectiles.append(RobotBullet(self,self.pattern_heading.rotate(angle),BOSS_ROCKET[self.stage],400,400,1 if self.stage==2 else 2 if self.stage==3 else 0));self.pattern_time=.12
            else:self.pattern=None;self.special_cd=3.5
            return True
        if self.pattern=='charge':
            if self.pattern_time>0:return True
            self.pattern='dashing';self.dash_remaining=300.
        if self.pattern=='dashing':
            step=min(self.dash_remaining,(240+60*self.stage)*dt);a=self.pos.copy();b=clamp_actor(a+self.pattern_heading*step,movement_radius(self))
            for o in list(ctx.obstacles):
                if o.kind=='wall' and swept_circle_rect(a,b,self.radius,o.rect) is not None:ctx.obstacles.remove(o);debris(o.rect.center)
            self.pos=move_circle(a,b-a,movement_radius(self),ctx.obstacles);self.dash_remaining-=step
            for f in (*ctx.fighters,*ctx.bears):
                if f.alive and f.team!=self.team and f not in self.dash_hits and segment_dist(f.pos,a,self.pos)<=self.radius+f.radius:
                    self.dash_hits.add(f)
                    if f.hurt(BOSS_CHARGE[self.stage],self)>0:push_enemy(self,f,self.pos,70)
            if self.dash_remaining<=0 or self.pos.distance_squared_to(a)<.01:self.pattern=None;self.special_cd=3.5
            return True
        return False
    def draw(self):
        if not self.alive:return
        p=self.pos;scale=self.radius/18;col=(250,250,255) if pygame.time.get_ticks()<getattr(self,'flash_until',0) else self.color
        x,y=map(int,p);w=round(33*scale);h=round(26*scale)
        smooth_draw132.ellipse(screen,(32,46,45),(x-w//2,y-4,w,round(12*scale)))
        for sign in (-1,1):smooth_draw132.rect(screen,(52,61,73),(x+sign*w*.25-5*scale,y-8*scale,10*scale,17*scale),border_radius=3)
        smooth_draw132.rect(screen,col,(x-w//2,y-h,w,h),border_radius=6)
        smooth_draw132.rect(screen,(44,48,62),(x-w*.42,y-h*1.55,w*.84,h*.65),border_radius=6)
        smooth_draw132.rect(screen,col,(x-w*.36,y-h*1.49,w*.72,h*.55),border_radius=5)
        for sign in (-1,1):smooth_draw132.circle(screen,(252,63,54),(x+sign*w*.18,y-h*1.18),max(2,round(3*scale)))
        if self.kind==1:smooth_draw132.line(screen,(47,51,63),p,p+self.facing5*30,7)
        else:
            for sign in (-1,1):smooth_draw132.circle(screen,(200,68,57),p+pygame.Vector2(sign*w*.52,-h*.4),max(3,round(8*scale)))
        if self.pattern and self.pattern!='dashing':smooth_draw132.line(screen,(255,178,76),p,p+self.pattern_heading*80,3)
        draw_health_bar(x,y-h*1.65-8,self.hp,self.max_hp,width=max(46,w),color=(235,90,77));draw_text(int(self.hp),x,y-h*1.65-19,WHITE,SMALL,True)
        if self.age>=25 and self.kind!=3 and not self.support and active_mode=='로보 럼블':smooth_draw132.circle(screen,(245,150,46),p,self.radius+5,2)

# ===== src/robots/boss_rocket.py =====
class BossLob:
    def __init__(self,owner,pos,stage):
        self.owner=owner;self.team=owner.team;self.pos=pos;self.stage=stage;self.life=8.;self.radius=99.9;self.vel=pygame.Vector2();self.pierce=True;self.damage=BOSS_LOB[stage];self.color=(255,112,43);self.hit=False;self.tick=1;self.age=0.
    def update(self,dt,obstacles,fighters,bears):
        self.age+=dt;self.life=max(0.,8-self.age)
        if self.age<2-1e-8:return True
        if not self.hit:
            self.hit=True;destroy_area(self.pos,self.radius,obstacles)
            for f in (*fighters,*bears):
                if f.alive and f.team!=self.team and f.pos.distance_to(self.pos)<=self.radius+f.radius:
                    if f.hurt(self.damage,self.owner)>0:push_enemy(self.owner,f,self.pos,70)
            add_effect(self.pos,self.radius,self.color,.4,5)
        while self.tick<=6 and self.age+1e-8>=2+self.tick:
            self.tick+=1
            for f in (*fighters,*bears):
                if f.alive and f.team!=self.team and f.pos.distance_to(self.pos)<=self.radius+f.radius:f.hurt(400+self.stage*100,self.owner)
        return self.life>1e-8
    def draw(self):
        smooth_draw132.circle(screen,(255,75,64) if not self.hit else (255,153,52),self.pos,round(self.radius),3)
        for i in range(8):
            q=self.pos+pygame.Vector2(20+(i%3)*23,0).rotate(i*45)
            if self.hit:smooth_draw132.circle(screen,(242,91,32),q,8)
            else:smooth_draw132.line(screen,(244,90,65),q,q+(6,6),2)

# ===== src/modes/extra_rules.py =====
class ExtraRules:
    """One controller for special match objectives, queueing, records and HUD."""
    def __init__(self,ctx):
        self.wave=0;self.next_wave=0.;self.queue=deque();self.banner='';self.banner_time=0.;self.banner_color=WHITE;self.boss=None;self.saved=False;self.best=0.;self.level=boss_level()
        if ctx.mode=='보스전':
            self.boss=PVERobot(pygame.Vector2(ARENA.center),3,raid_level=self.level);ctx.fighters.append(self.boss);ctx.no_opponents=False;self.next_wave=29-self.level;self.next_wave=max(20,self.next_wave)
        elif ctx.mode=='빅 게임':self.boss=next(f for f in ctx.fighters if f.big_brawler)
    def announce(self,text,color):self.banner=text;self.banner_color=color;self.banner_time=3.
    def enqueue_wave(self,ctx):
        self.wave+=1;w=self.wave
        if ctx.mode=='로보 럼블':
            counts=RUMBLE_COUNTS[w-1] if w<=9 else (6,6,6)
            if w%5==0:self.queue.appendleft((3,0 if w==5 else 1 if w==10 else 2))
            for k,n in enumerate(counts):
                for i in range(n):
                    tier=0 if w<=4 else 1 if w<=7 else 2 if w==8 else 2 if w==9 and i%2==0 else 3
                    self.queue.append((k,tier))
            self.next_wave+=22 if w%5==0 else 12
        else:
            tier=min(3,(w-1)//5);n=(2,2,3,3,4)[(w-1)%5]
            for i in range(n):self.queue.append((random.randrange(2 if tier==0 else 3),tier))
            self.next_wave+=max(20,29-self.level)
    def robot_count(self,ctx):
        return sum(f.alive and getattr(f,'pve_robot',False) and f is not self.boss for f in ctx.fighters)
    def robot_cap(self,ctx):return 18 if ctx.mode=='로보 럼블' else 17
    def spawn_queue(self,ctx):
        count=self.robot_count(ctx);cap=self.robot_cap(ctx)
        while self.queue and count<cap:
            k,tier=self.queue[0];a=ARENA;d=75;p=None
            for _ in range(20):
                side=random.randrange(4)
                q=pygame.Vector2(a.left+d if side==0 else a.right-d,random.uniform(a.top+d,a.bottom-d)) if side<2 else pygame.Vector2(random.uniform(a.left+d,a.right-d),a.top+d if side==2 else a.bottom-d)
                if valid_position(q,ACTOR_MOVE_RADIUS,ctx.obstacles):p=q;break
            if p is None:break
            self.queue.popleft();robot=PVERobot(p,k,tier,support=ctx.mode=='보스전');ctx.fighters.append(robot);count+=1
            if k==3:self.announce(BOSS_STAGE_NAMES[tier]+' 보스 출현!',ROBOT_COLORS[tier])
    def record(self,ctx,won=False):
        if self.saved:return
        self.saved=True
        if ctx.mode=='로보 럼블':
            d=profile.setdefault('rumble_records',{});self.best=float(d.get('best',0));d['best']=max(self.best,ctx.elapsed);d['wave']=max(int(d.get('wave',0)),self.wave)
            b=d.setdefault('brawlers',{}).setdefault(ctx.player.name,{});b['best']=max(float(b.get('best',0)),ctx.elapsed);b['wave']=max(int(b.get('wave',0)),self.wave)
        elif ctx.mode=='보스전' and won:
            d=profile.setdefault('boss_records',{});d['highest']=max(int(d.get('highest',-1)),self.level);times=d.setdefault('times',{});key=str(self.level);times[key]=min(float(times.get(key,ctx.elapsed)),ctx.elapsed)
            b=d.setdefault('brawlers',{}).setdefault(ctx.player.name,{});b[key]=min(float(b.get(key,ctx.elapsed)),ctx.elapsed)
        save_profile()
    def tick(self,ctx,dt):
        global active_ball
        self.banner_time=max(0.,self.banner_time-dt)
        if ctx.mode=='바스켓 브롤':
            ctx.ball.update(ctx.fighters,dt,ctx.obstacles)
            if ctx.ball.goal_reached():
                ctx.score[ctx.ball.scoring_team]+=ctx.ball.points;ctx.ball=BasketBall();active_ball=ctx.ball
                for f in ctx.fighters:
                    rebuild_actor(f,respawn_point(ctx,f));clear_round_protection(f)
                ctx.respawn_timers.clear();ctx.projectiles.clear();ctx.bears.clear();current_mines.clear();current_totems.clear();current_effects.clear();fire_zones.clear();ghosts.clear();ghost_visuals.clear();clear_damian_walls127(ctx.obstacles)
                if max(ctx.score)>=5:ctx.game_over=True;ctx.result='블루 팀 승리!' if ctx.score[0]>ctx.score[1] else '레드 팀 승리!'
            return
        if ctx.mode=='빅 게임':
            if not self.boss.alive and not revive_pending(self.boss):ctx.game_over=True;ctx.result='승리! 거대 브롤러 처치' if ctx.player.team==0 else '패배! 거대 브롤러 처치됨'
            elif ctx.elapsed>=BIG_MATCH_TIME:ctx.game_over=True;ctx.result='승리! 2분 생존' if ctx.player.team==1 else '패배! 거대 브롤러 생존'
            return
        # Dead robots are discarded after their last attack tick. No respawn or accumulated corpses.
        ctx.fighters[:]=[f for f in ctx.fighters if not getattr(f,'pve_robot',False) or f.alive or f is self.boss]
        if ctx.mode=='로보 럼블' and ctx.objectives[0]['hp']<=0:
            ctx.game_over=True;ctx.result='금고 파괴 · '+format_time(ctx.elapsed);self.record(ctx);return
        if ctx.mode=='보스전':
            if not self.boss.alive:ctx.game_over=True;ctx.result='승리! 보스 처치';self.record(ctx,True);return
            if not any(f.team==0 and (f.alive or revive_pending(f)) for f in ctx.fighters):ctx.game_over=True;ctx.result='패배! 아군 전멸';return
            for cube in ctx.cubes:
                if cube.alive:
                    f=next((f for f in ctx.fighters if f.alive and f.team==0 and f.pos.distance_to(cube.pos)<28),None)
                    if f is not None:
                        cube.alive=False;grant_showdown_cube(f)
            ctx.cubes[:]=[c for c in ctx.cubes if c.alive]
        self.spawn_queue(ctx)
        if not self.queue and self.robot_count(ctx)<self.robot_cap(ctx) and ctx.elapsed+1e-8>=self.next_wave:
            # Keep at most one pending wave; do not catch up many missed waves at once.
            self.next_wave=max(self.next_wave,ctx.elapsed)
            self.enqueue_wave(ctx);self.spawn_queue(ctx)
    def draw_world(self,ctx):
        if ctx.mode=='바스켓 브롤':ctx.ball.draw_court()
    def draw_hud(self,ctx):
        if ctx.mode in PVE_MODES:
            label=f'WAVE {self.wave} · 대기 {len(self.queue)}'
            if ctx.mode=='로보 럼블':label+=f' · 금고 {int(ctx.objectives[0]["hp"]):,}/40,000'
            else:label+=' · '+BOSS_LEVEL_NAMES[self.level]
            ui_text(label,500,57,WHITE,SMALL,True)
        bosses=[f for f in ctx.fighters if f.alive and (getattr(f,'big_brawler',False) or getattr(f,'pve_robot',False) and f.kind==3)]
        for i,b in enumerate(bosses[:4]):
            y=78+i*22;smooth_draw132.rect(screen,(34,35,48),(300,y,400,17),border_radius=5);smooth_draw132.rect(screen,b.color,(300,y,round(400*clamp(b.hp/b.max_hp,0,1)),17),border_radius=5);ui_text(f'{b.name}  {int(b.hp):,}',500,y+8,WHITE,SMALL,True)
        if self.banner_time>0:draw_center_banner82(self.banner,self.banner_color)
    def draw_result(self,ctx):
        if ctx.mode=='로보 럼블':
            text=f'생존 {format_time(ctx.elapsed)} · WAVE {self.wave} · 최고 {format_time(profile.get("rumble_records",{}).get("best",0))}'
            if ctx.elapsed>self.best:text+=' · NEW RECORD!'
            ui_text(text,500,574,UI_GOLD,SMALL,True)
        elif ctx.mode=='보스전':ui_text(BOSS_LEVEL_NAMES[self.level]+' · '+format_time(ctx.elapsed),500,574,UI_GOLD,FONT,True)

# ===== src/expansion/gameplay120.py =====
MAP_PACK120=('교차로','외곽 요새')
SKIN_NAMES120=('기본 스킨','민트 스킨','황금 스킨','네온 스킨')

def new_map120(mode,variant):
    # Existing arena dimensions and spawn/goal rules remain unchanged. Large maps
    # retain their base cover; new bush clusters are nonblocking.
    if mode in MAP_SIZES:
        w,h=MAP_SIZES[mode];base={(x,y):k for x,y,k in special_cells(mode)}
        fractions=((.28,.33),(.72,.67),(.28,.67),(.72,.33)) if variant=='교차로' else ((.15,.45),(.85,.55),(.15,.55),(.85,.45))
        for fx,fy in fractions:
            x,y=round(w*fx),round(h*fy)
            for a,b in ((x,y),(x+1,y)):
                if 2<=a<w-2 and 2<=b<h-2:base.setdefault((a,b),'bush')
        return [(x,y,k) for (x,y),k in base.items()]
    half=[(7,5,'wall'),(8,5,'wall'),(11,9,'steel'),(6,13,'bush'),(7,13,'bush'),(11,3,'bush')] if variant=='교차로' else [(6,4,'steel'),(7,4,'wall'),(6,5,'wall'),(10,13,'wall'),(11,13,'wall'),(9,7,'bush'),(10,7,'bush')]
    cells=half+[(30-x,19-y,k) for x,y,k in half]
    return cells+[(14,4,'bush'),(16,15,'bush')]

@lru_cache(maxsize=64)
def volt_art(facing,step,flash):
    # Single-eye electro robot. Draw at 4x in the existing shared sprite cache.
    s=pygame.Surface((256,256),pygame.SRCALPHA);d=hd_draw
    ink=(23,31,54);joint=(44,61,82);shade=(80,99,145)
    steel=(144,180,215);silver=(201,231,250);white=(244,252,255)
    blue=(15,132,205);cyan=(54,225,255);glow=(164,252,255)
    def panel(points,color):
        d.polygon(s,color,points);d.polygon(s,ink,points,1)
    def ring(x,y,r,color):
        d.circle(s,ink,(x,y),r);d.circle(s,color,(x,y),r-1)
    def bolt(x,y,scale=1,color=cyan):
        pts=[(x+u*scale,y+v*scale) for u,v in ((1,-5),(-4,1),(0,1),(-2,6),(5,-2),(1,-2))]
        d.polygon(s,color,pts)
    # Narrow articulated legs and broad plated boots, with alternating steps.
    for sign in (-1,1):
        x=32+sign*8;y=step*sign
        ring(x,44,5,joint)
        d.rect(s,ink,(x-4,45,8,9+y),border_radius=2)
        d.line(s,cyan,(x-2,49+y),(x+2,49+y),1)
        panel([(x-5,51+y),(x+4,51+y),(x+6,55+y),(x+6,62+y),(x-6,62+y),(x-6,55+y)],shade)
        panel([(x-5,51+y),(x+4,51+y),(x+5,55+y),(x,58+y),(x-5,55+y)],silver)
        d.line(s,cyan,(x-4,57+y),(x,59+y),1);d.line(s,cyan,(x,59+y),(x+4,57+y),1)
    # Segmented waist and silver hip plate.
    d.rect(s,ink,(24,34,16,12),border_radius=3)
    d.rect(s,joint,(26,35,12,9),border_radius=2)
    for y in (37,40):d.line(s,shade,(27,y),(37,y),1)
    panel([(23,42),(41,42),(40,47),(32,50),(24,47)],steel)
    d.line(s,silver,(25,43),(39,43),1)
    # Arms behind the chest. The cannon is intentionally asymmetric.
    for x in (15,49):ring(x,28,7,steel)
    d.line(s,ink,(16,30),(10,40),8);d.line(s,joint,(16,30),(10,40),6)
    d.line(s,ink,(48,30),(54,42),8);d.line(s,joint,(48,30),(54,42),6)
    d.line(s,cyan,(50,35),(54,33),1)
    panel([(48,39),(57,37),(60,45),(58,51),(51,52),(48,46)],steel)
    panel([(51,41),(57,39),(59,45),(53,47)],silver)
    d.line(s,cyan,(51,47),(57,45),1)
    ring(55,51,4,shade)
    # Chest armor with electric core and edge lighting.
    panel([(18,26),(26,23),(38,23),(46,26),(46,34),(39,39),(25,39),(18,34)],steel)
    panel([(20,26),(27,24),(37,24),(44,26),(40,33),(32,36),(24,33)],silver)
    d.line(s,blue,(21,34),(27,37),2);d.line(s,blue,(37,37),(43,34),2)
    d.line(s,cyan,(21,34),(27,36),1);d.line(s,cyan,(37,36),(43,34),1)
    bolt(32,30,1,blue);bolt(32,30,.72,cyan)
    # Large electric arm cannon, visible muzzle and charge coils.
    panel([(5,34),(15,32),(22,38),(21,48),(15,54),(4,52),(1,45)],shade)
    panel([(5,35),(15,34),(19,39),(17,45),(6,44),(3,40)],silver)
    d.rect(s,blue,(7,36,8,7),border_radius=1);bolt(11,39,.58,glow)
    for y in (44,47):d.line(s,cyan,(4,y),(17,y+1),2)
    ring(10,49,10,steel);ring(10,49,8,blue);ring(10,49,6,joint)
    d.circle(s,cyan,(10,49),4);d.circle(s,glow,(10,49),2)
    d.line(s,white,(7,46),(9,45),1)
    # Neck, recognizable rounded rectangular head, and ONE circular lens.
    d.rect(s,ink,(27,19,10,9),border_radius=2)
    d.line(s,cyan,(28,25),(36,25),1)
    for x in (17,47):ring(x,15,5,shade)
    panel([(19,12),(15,4),(22,8),(24,15)],cyan)
    panel([(45,12),(49,4),(42,8),(40,15)],cyan)
    d.rect(s,ink,(18,1,28,24),border_radius=9)
    d.rect(s,steel,(19,2,26,22),border_radius=8)
    d.rect(s,silver,(20,2,24,19),border_radius=7)
    d.line(s,white,(24,4),(32,3),1)
    ring(32,13,10,joint);ring(32,13,8,shade);ring(32,13,6,blue)
    d.circle(s,cyan,(32,13),5);d.circle(s,glow,(32,13),3)
    d.circle(s,white,(33.5,11),1.8)
    d.line(s,cyan,(22,20),(25,22),1);d.line(s,cyan,(39,22),(42,20),1)
    if facing<0:s=pygame.transform.flip(s,True,False)
    if flash:s.fill((80,80,80,0),special_flags=pygame.BLEND_RGBA_ADD)
    return s

@lru_cache(maxsize=192)
def skin_art120(sprite,skin):
    # Color variants only; do not mutate shared cached originals or alpha.
    result=sprite.copy();palette=((255,255,255),(145,255,211),(255,210,108),(224,145,255))[skin]
    result.fill((*palette,255),special_flags=pygame.BLEND_RGBA_MULT)
    hi=native_image134(sprite).copy();hi.fill((*palette,255),special_flags=pygame.BLEND_RGBA_MULT)
    return register_native134(result,hi)

def selected_skin_preview120(name,size):
    sprite=lobby_sprite(name,size);skin=int(profile['brawlers'][name].get('skin',0))%4
    return skin_art120(sprite,skin) if skin else sprite

def health_trail120(f):
    now=pygame.time.get_ticks();hp=max(0.,f.hp)
    old=getattr(f,'_hp_visual120',hp);prev=getattr(f,'_hp_visual_time120',now)
    if hp>=old or not f.alive:old=hp
    elif now-getattr(f,'_impact_time120',0)>100:old=max(hp,old-f.max_hp*min(.1,max(0.,(now-prev)/1000.))*1.7)
    f._hp_visual120=old;f._hp_visual_time120=now;return old

def recovery_safe120(bot,enemy,obstacles):
    if enemy is None:return True
    # A retreating bot stops shooting only once all known nearby threats are screened.
    if bot.hp>=bot.max_hp*.58:return False
    for e in (*active_fighters,*active_bears,enemy):
        if e.alive and e.team!=bot.team and visible_to(bot,e):
            d=bot.pos.distance_to(e.pos)
            if d<90 or (d<getattr(e,'attack_range',75)+40 and (getattr(e,'name','') in ('발리','더그','시리우스') or not wall_blocks(e.pos,bot.pos,obstacles))):return False
    return getattr(bot,'_dodge68',None) is None

def team_spacing120(bot,fighters,enemy,obstacles,dt):
    # The existing mode objective rules run before this optional lane steering.
    if active_mode not in ('브롤 볼','젬 그랩','녹아웃','바운티','핫존','하이스트') or enemy is None or bot.hp<bot.max_hp*.45:return False
    if bot.name in ('더그','포코','에드거','모티스','엘 프리모','미나','스타 노바'):return False
    if active_ball is not None and active_ball.owner is bot:return False
    allies=[a for a in fighters if a.alive and a.team==bot.team and not getattr(a,'pve_robot',False)]
    if len(allies)<2 or bot not in allies:return False
    if bot.pos.distance_to(enemy.pos)<bot.attack_range*.62:return False
    if _tick68>=getattr(bot,'_lane_due120',-1):
        bot._lane_due120=_tick68+24;bot._lane_goal120=None
        crowded=any(a is not bot and a.pos.distance_squared_to(bot.pos)<80**2 for a in allies)
        if crowded:
            slot=allies.index(bot);side=-1 if slot%2==0 else 1
            heading=direction(bot.pos,enemy.pos);options=[bot.pos+heading.rotate(a)*100 for a in (side*75,-side*75,side*110)]
            hazards=tuple(_candy_hazards68(bot,getattr(bot,'_tactic_shots68',())))
            legal=[q for q in options if valid_position(q,movement_radius(bot),obstacles) and not storm_contains73(q) and not _hazard_depth68(q,hazards) and first_movement_wall_hit(bot.pos,q,movement_radius(bot),obstacles,True)[1] is None]
            if legal:bot._lane_goal120=max(legal,key=lambda q:min(q.distance_squared_to(a.pos) for a in allies if a is not bot))
    q=getattr(bot,'_lane_goal120',None)
    if q is None or q.distance_squared_to(bot.pos)<18**2:return False
    bot_move_toward(bot,q,dt,obstacles);return True

def should_hyper120(bot,fighters,bears):
    if blocked63(bot) or hyper_on(bot) or bot.knockback_timer>0:return False
    if bot.name=='시리우스' and not bot.shadow_inventory.stock:return False
    if not difficulty:return bot.super_charge>=100 or any(e.alive and e.team!=bot.team and e.pos.distance_squared_to(bot.pos)<(bot.attack_range+50)**2 for e in fighters)
    enemy=get_target(bot,fighters,bears)
    if enemy is None:return False
    distance_to_enemy=bot.pos.distance_to(enemy.pos)
    if distance_to_enemy>max(bot.attack_range+55,220):return False
    if bot.hp<bot.max_hp*.25 and distance_to_enemy>110:return False
    if bot.ammo<=0 and bot.super_charge<100:return False
    if bot.name not in ('발리','더그','시리우스','모티스','에드거','엘 프리모','파이퍼','체스터') and wall_blocks(bot.pos,enemy.pos,current_obstacles):return False
    return True

def resource_claim120(bot,point,fighters):
    if not difficulty:return True
    if bot.hp<bot.max_hp*.25:return False
    team=[a for a in fighters if a.alive and a.team==bot.team and not a.human and a.hp>=a.max_hp*.25 and not blocked63(a)]
    if not team:return True
    # Human is never forced to claim; prefer bots that can reach the object.
    def cost(a):return a.pos.distance_to(point)+(70 if wall_blocks(a.pos,point,current_obstacles) else 0)+(35 if a.hp<a.max_hp*.5 else 0)
    return min(team,key=cost) is bot

def ammo_attack120(bot,target,obstacles):
    if not difficulty or bot.ammo>1 or bot.name not in ('셸리','보','파이퍼','스파크'):return True
    if getattr(bot,'_storm_steering',False) or bot.hp<bot.max_hp*.45:return True
    d=distance(bot.pos,target.pos)
    if target.hp<=bot.damage or d<max(85.,bot.attack_range*.75):return True
    if getattr(target,'ammo',3)==0:return True
    # Preserve the last round if a moving opponent is beyond effective range.
    v=getattr(target,'_actual_vel68',None)
    return v is None or v.length_squared()<30**2 or not wall_blocks(bot.pos,lead68(bot,target),obstacles) and d<=bot.attack_range*.9

def ai_volt(bot,fighters,bears,dt,obstacles,shots):
    if blocked63(bot):return
    enemy=get_target(bot,fighters,bears)
    if enemy is None:search_for_enemy(bot,dt,obstacles);return
    d=distance(bot.pos,enemy.pos);clear=not wall_blocks(bot.pos,enemy.pos,obstacles);aim=lead68(bot,enemy)
    if bot.gadget_cd<=0 and ((bot.gadget_choice==0 and clear and d<=spark_initial_range(bot) and normal_attack_ready(bot) and spark_live_orb(bot,shots) is None) or (bot.gadget_choice==1 and d<=60+enemy.radius)):
        bot.use_gadget(bot.pos,bears,fighters)
    if bot.super_charge>=100 and spark_held(bot,shots) is not None:bot.use_super(aim,shots,fighters,bears)
    if d>200 or not clear:bot_move_toward(bot,enemy.pos,dt,obstacles)
    elif d<100:bot_move_toward(bot,bot.pos+direction(enemy.pos,bot.pos)*100,dt,obstacles)
    if clear and d<=spark_initial_range(bot) and normal_attack_ready(bot) and spark_live_orb(bot,shots) is None and ammo_attack120(bot,enemy,obstacles):bot.attack(aim,shots,fighters,bears)

def auto_aim_point120(bot,target,ultimate=False):
    if not ultimate:return lead68(bot,target,full=True)
    if bot.name=='스파크':return target.pos
    if bot.name=='체스터' and chester_kind(bot) in (0,5):
        v=getattr(target,'_actual_vel68',pygame.Vector2())
        if v.length_squared()<=240**2:return bounded_point(target.pos+v*CHESTER_BOMB_FLIGHT)
    return target.pos

# ===== src/tests/self_tests.py =====
def run_self_tests():
    """Run with --self-test on a machine with pygame; never write a live profile."""
    import unittest
    class EngineTests(unittest.TestCase):
        def setUp(self):
            random.seed(90)
        def tearDown(self):
            release_match_references()
        def test_spark121(self):
            configure_world('브롤 볼')
            f=create_fighter(300,350,0,'스파크',True);e=create_fighter(450,350,1,'셸리')
            f.star=-1;shots=[];self.assertEqual(f.ammo,1);self.assertEqual(f.attack_range,270.)
            f.attack(e.pos,shots,[f],[]);orb=shots[0];self.assertEqual(orb.damage,2200.);self.assertEqual(f.ammo,0)
            self.assertTrue(orb.update(150/330,[],[f],[]));self.assertTrue(spark_stop(f,shots));self.assertFalse(spark_stop(f,shots))
            self.assertAlmostEqual(orb.redirect_range(),180.);self.assertTrue(orb.update(1.,[],[f,e],[]))
            self.assertEqual(e.hp,e.max_hp);self.assertTrue(spark_redirect(f,shots,(450,500)));self.assertFalse(orb.freeze());self.assertAlmostEqual(orb.life*330,180.)
            f.ammo=1;f.attack_cooldown=0.;f.attack(e.pos,shots,[f,e],[])
            self.assertEqual(len(shots),1);self.assertEqual(f.ammo,1)
            self.assertFalse(orb.update(.6,[],[f],[]))
            f.attack(e.pos,shots,[f,e],[]);orb=shots[-1];self.assertTrue(orb.freeze())
            f.super_charge=100.;e.pos=orb.pos+pygame.Vector2(50,0);e.invulnerable_timer=0.;e.respawn_protection=0.
            f.use_super(e.pos,shots,[f,e],[]);self.assertTrue(orb.spent);self.assertEqual(e.hp,e.max_hp-3000);self.assertEqual(e.root_timer,1.5)
            self.assertFalse(orb.update(.01,[],[f,e],[]));self.assertEqual(f.super_charge,18.)
            f.super_charge=100.;f.use_super(e.pos,shots,[f,e],[]);self.assertEqual(f.super_charge,100.)
            self.assertTrue(refill_player(f));self.assertEqual(f.ammo,1)
            f.attack_cooldown=0.;f.attack(e.pos,shots,[f],[]);orb=shots[-1];self.assertTrue(orb.freeze());self.assertTrue(orb.update(1.99,[],[f],[]));self.assertFalse(orb.update(.01,[],[f],[]))
            self.assertEqual(hyper_duration(f),7.)
            for mode in MODES:
                for variant in MAP_PACK120:self.assertTrue(map_cells(mode,variant))
            a=volt_art(1,0,False);self.assertIs(a,volt_art(1,0,False));self.assertEqual(skin_art120(a,2).get_size(),a.get_size())
            self.assertEqual(shadow_spec(f),('스파크',False))
        def test_spark122_abilities(self):
            configure_world('브롤 볼')
            f=create_fighter(300,350,0,'스파크',True);e=create_fighter(380,350,1,'셸리')
            f.star=1;f.gadget_choice=0;f.super_charge=f.hyper_charge=0.;e.invulnerable_timer=e.respawn_protection=0.
            shots=[];f.use_gadget(e.pos,[],[f,e]);self.assertTrue(f.spark_armed)
            f.attack(e.pos,shots,[f,e],[]);orb,trail=shots
            self.assertEqual(orb.radius,9.);self.assertFalse(f.spark_armed)
            self.assertFalse(orb.update(.4,[],[f,e],[]));self.assertAlmostEqual(e.hp,e.max_hp-2200.)
            self.assertEqual(e.spark_root_left,1.5);self.assertEqual(e.spark_slow_left,.5)
            self.assertAlmostEqual(f.super_charge,20.);self.assertAlmostEqual(f.hyper_charge,6.)
            e.pos=pygame.Vector2(800,350);tick_spark_status([f,e],[],shots,1.)
            self.assertAlmostEqual(e.hp,e.max_hp-2400.);self.assertAlmostEqual(f.super_charge,20.)
            self.assertEqual(RELOAD['스파크'],1.6);self.assertEqual(GADGET_COOLDOWNS['스파크'],(20,20))
            f.star=0;f.hyper_timer=5.;f.ammo=1;f.attack_cooldown=0.;shots=[]
            f.attack(e.pos,shots,[f,e],[]);orb=shots[0];f.hyper_timer=0.
            self.assertEqual(orb.initial_range,360.)
            for i in range(3):
                self.assertTrue(orb.freeze());before=orb.life*330
                self.assertTrue(orb.redirect(e.pos,[f,e],[]));self.assertAlmostEqual(orb.life*330,before+90.)
            self.assertEqual(len(orb.stop_marks),3)
            f.super_charge=0.;self.assertFalse(orb.freeze())
            f.gadget_choice=1;f.gadget_cd=0.;e.pos=f.pos+pygame.Vector2(50,0)
            f.use_gadget(f.pos,[],[f,e]);self.assertEqual(e.spark_root_left,1.5);self.assertEqual(f.spark_speed_left,3.)
        def test_spark124_live_orb_and_preferences(self):
            configure_world('브롤 볼')
            f=create_fighter(300,350,0,'스파크',True);g=create_fighter(300,450,1,'스파크')
            shots=[];f.star=-1;g.star=-1
            f.attack((600,350),shots,[f],[]);orb=shots[0]
            g.attack((600,450),shots,[g],[])
            self.assertEqual(len(shots),2);self.assertIs(spark_live_orb(f,shots),orb)
            f.ammo=1;f.attack_cooldown=0.;f.attack((600,350),shots,[f],[])
            self.assertEqual(len(shots),2);self.assertEqual(f.ammo,1)
            self.assertTrue(spark_stop(f,shots));f.attack((600,350),shots,[f],[])
            self.assertEqual(len(shots),2);self.assertEqual(f.ammo,1)
            self.assertAlmostEqual(orb.redirect_range(),330.)
            self.assertFalse(orb.update(2.,[],[f],[]));self.assertIsNone(spark_live_orb(f,shots))
            f.attack((600,350),shots,[f],[]);self.assertEqual(len(shots),3)
            data=profile['brawlers']['스파크'];prior=data.get('stop_mode')
            try:
                for mode,space,click in (('space',True,False),('click',False,True),('both',True,True)):
                    self.assertTrue(set_spark_stop_mode(mode));self.assertEqual(spark_stop_mode(),mode)
                    self.assertEqual(spark_stop_enabled('space'),space);self.assertEqual(spark_stop_enabled('click'),click)
                data['stop_mode']='invalid';self.assertEqual(spark_stop_mode(),'both')
                self.assertFalse(set_spark_stop_mode('invalid'))
            finally:
                if prior is None:data.pop('stop_mode',None)
                else:data['stop_mode']=prior
        def test_spark123_chain(self):
            configure_world('브롤 볼')
            f=create_fighter(300,350,0,'스파크',True);e=create_fighter(350,350,1,'셸리');other=create_fighter(500,350,1,'니타')
            f.star=-1;f.hyper_timer=5.;f.super_charge=100.;shots=[]
            f.attack(e.pos,shots,[f,e,other],[]);orb=shots[0]
            for x in (300,320,500):
                orb.pos=pygame.Vector2(x,350);self.assertTrue(orb.freeze());self.assertTrue(orb.redirect((600,350),[f],[]))
            orb.pos=pygame.Vector2(330,350);self.assertTrue(orb.freeze());self.assertFalse(orb.redirect((600,350)))
            self.assertEqual(len(orb.burst_centers()),4)
            for actor in (e,other):actor.invulnerable_timer=actor.respawn_protection=0.
            f.use_super(e.pos,shots,[f,e,other],[])
            self.assertTrue(orb.spent);self.assertFalse(orb.stop_marks)
            for actor in (e,other):
                self.assertAlmostEqual(actor.hp,actor.max_hp-3150.);self.assertEqual(actor.spark_stun_left,1.5)
                self.assertAlmostEqual(actor.knockback_timer,30./420)
            self.assertAlmostEqual(f.super_charge,36.)
        def test_new_target120(self):
            global current_obstacles,active_fighters,difficulty
            prior=difficulty;difficulty=2
            try:
                configure_world('브롤 볼');current_obstacles=ObstacleList([Obstacle((350,300,25,100))])
                f=create_fighter(300,350,0,'스파크',True);near=create_fighter(400,350,1,'셸리');far=create_fighter(300,500,1,'니타')
                active_fighters=[f,near,far];self.assertIs(get_target(f,active_fighters,[]),far)
                f.human=False;f._target_due68=-1;self.assertIs(get_target(f,active_fighters,[]),far)
            finally:difficulty=prior
        def test_roster(self):
            self.assertEqual(len(BRAWLER_CLASSES),18)
            for name,cls in BRAWLER_CLASSES.items():
                with self.subTest(name=name):
                    fighter=create_fighter(300,350,0,name,True)
                    self.assertIsInstance(fighter,cls)
                    self.assertGreater(fighter.hp,0)
        def test_modes(self):
            self.assertEqual(len(MODES),14)
            for mode in MODES:
                with self.subTest(mode=mode):
                    ctx=MatchContext(mode,'셸리',0)
                    self.assertTrue(ctx.player.alive)
                    self.assertEqual(ctx.player.invulnerable_timer,0)
                    ctx.countdown=0.
                    for _ in range(12):
                        if ctx.simulate_tick(pygame.key.get_pressed()):break
                    ctx.steps=1
                    ctx.mouse=ctx.player.pos+pygame.Vector2(50,0)
                    ctx.render_frame(SIM_DT68)
                    release_match_references()
        def test_actor_overlap_movement(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            p=create_fighter(300,350,0,'셸리',True)
            ally=create_fighter(350,350,0,'니타');enemy=create_fighter(350,350,1,'더그')
            owner=create_fighter(400,350,0,'시리우스');bears=[]
            owner.shadow_controller.spawn([('셸리',False)],[p,ally,enemy,owner],bears,pygame.Vector2(-1,0))
            shadow=bears[0];shadow.pos=pygame.Vector2(350,350)
            for _ in range(120):p.move(1,0,1/120,current_obstacles)
            self.assertGreater(p.pos.x,350.)
            self.assertEqual(ally.pos,enemy.pos);self.assertEqual(shadow.pos,enemy.pos)
            wall=Obstacle((420,300,30,100));terrain=ObstacleList([wall]);p.pos=pygame.Vector2(380,350)
            for _ in range(180):p.move(1,0,1/120,terrain)
            self.assertLessEqual(p.pos.x+movement_radius(p),420.01)
        def test_narrow_passage101(self):
            global active_mode,current_obstacles,active_objectives
            configure_world('하이스트');active_mode='하이스트'
            terrain=ObstacleList([Obstacle((185,215,30,300)),Obstacle((245,215,30,300))]);current_obstacles=terrain
            p=create_fighter(230,180,0,'셸리',True);make_big(p);hit_radius=p.radius
            for _ in range(500):p.move(0,1,SIM_DT68,terrain)
            self.assertGreater(p.pos.y,515);self.assertEqual(p.radius,hit_radius)
            self.assertEqual(movement_radius(p),13.)
            a=pygame.Vector2(230,180);b=pygame.Vector2(230,550)
            self.assertTrue(compute_bot_path(a,b,13.,terrain))
            active_objectives=[safe_object(0,(350,400),80000)]
            self.assertFalse(circle_hits_obstacle(pygame.Vector2(350,400),13.,terrain))
            self.assertIsNotNone(objective_entry(pygame.Vector2(300,400),pygame.Vector2(400,400),active_objectives[0],0))
            active_mode='로보 럼블';self.assertFalse(circle_hits_obstacle(pygame.Vector2(350,400),13.,terrain))
            configure_world('브롤 볼')
        def test_ball_distance_and_preview(self):
            origin=pygame.Vector2(300,350);heading=pygame.Vector2(1,0)
            for boosted,expected in ((False,232.5),(True,330.)):
                ball=Ball();terrain=ObstacleList([])
                trace,goal=ball.predict(origin,heading,boosted,terrain)
                ball.launch(origin,heading,boosted,terrain)
                for _ in range(314):ball.advance_motion(SIM_DT68,terrain)
                self.assertAlmostEqual(origin.distance_to(ball.pos),expected,places=4)
                self.assertLess(trace[-1][0].distance_to(ball.pos),1e-4)
                self.assertFalse(goal)
        def test_nova_wall_and_healing(self):
            global current_obstacles
            owner=create_fighter(200,350,0,'스타 노바',True)
            ally=create_fighter(265,350,0,'셸리')
            enemy=create_fighter(375,350,1,'셸리')
            current_obstacles=ObstacleList([Obstacle((300,300,30,100))])
            owner.star=1;owner.super_charge=0.;ally.hp=ally.max_hp-192
            shot=NovaBolt(owner,0,960,NOVA_ALLY_HEAL)
            while shot.update(SIM_DT68,current_obstacles,[owner,ally,enemy],[]):pass
            self.assertEqual(enemy.hp,enemy.max_hp)
            self.assertAlmostEqual(owner.super_charge,2.5)
            self.assertEqual(ally.hp,ally.max_hp)
        def test_sirius_inventory_and_charge(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            owner=create_fighter(300,350,0,'시리우스',True);enemy=create_fighter(500,350,1,'셸리')
            owner.star=1;owner.update(1.3333333333334,[])
            self.assertAlmostEqual(owner.super_charge,100.);self.assertEqual(owner.hyper_charge,0.)
            self.assertFalse(sirius_ready(owner));owner.use_super(enemy.pos,[],[owner,enemy],[]);self.assertEqual(owner.super_charge,100.)
            for _ in range(2):SiriusShot(owner,enemy.pos,'moon',1200).hit(enemy)
            self.assertEqual(owner.shadow_inventory.stock,[('셸리',False)]);self.assertAlmostEqual(owner.hyper_charge,7.014)
            bears=[];owner.use_super(enemy.pos,[],[owner,enemy],bears);self.assertEqual(len(bears),1)
            shadow=bears[0];self.assertEqual(shadow.max_hp,4440);self.assertEqual(shadow_scale(shadow),.55)
            shadow.hp-=500;shadow.heal_delay=0.;shadow.update(2.,[]);self.assertEqual(shadow.hp,3940)
            owner.gadget_choice=1;owner.use_gadget(owner.pos,bears,[owner,enemy]);self.assertEqual(shadow.hp,4440)
            owner.hurt(100000);self.assertFalse(shadow.alive)
        def test_sirius_shadow_forms(self):
            global current_obstacles
            current_obstacles=ObstacleList([]);owner=create_fighter(400,350,0,'시리우스',True);owner.star=0;owner.hyper_timer=5.
            bears=[];stock=[('메그',False),('스타 노바',False),('시리우스',False)]
            owner.shadow_controller.spawn(stock,[owner],bears,pygame.Vector2(1,0))
            self.assertEqual(len(bears),3);meg,nova,copy=bears
            self.assertEqual(meg.hp,5550);self.assertEqual(nova.nova_form_timer,0);self.assertEqual(copy.hp,5100)
            meg.hurt(100000);self.assertFalse(meg.meg_mech);self.assertEqual(meg.hp,3600)
            copy.update(2.,[]);self.assertEqual(copy.super_charge,0);self.assertEqual(copy.hyper_charge,0)
            for name in ('포코','발리','파이퍼','니타'):
                stock=[(name,False)];owner.shadow_controller.spawn(stock,[owner],bears,pygame.Vector2(1,0))
            self.assertLessEqual(len(owner.shadow_controller.living()),6)
        def test_training_shadow(self):
            owner=create_fighter(300,350,0,'시리우스');bot=TrainingRobot(400,350);owner.star=1
            for _ in range(2):SiriusShot(owner,bot.pos,'moon',1200).hit(bot)
            self.assertEqual(owner.shadow_inventory.stock,[('시리우스',False)])
            global current_obstacles
            current_obstacles=ObstacleList([]);bears=[]
            SiriusShot(owner,bot.pos,'gadget').hit(bot,[owner,bot],bears)
            self.assertEqual(len(owner.shadow_inventory.stock),1);self.assertEqual(bot.slow_timer,2.)
            self.assertEqual(len(bears),1);self.assertEqual(bears[0].name,'시리우스')
            self.assertLess(bears[0].pos.distance_to(bot.pos),150)
        def test_sirius_gadget_speed(self):
            owner=create_fighter(300,350,0,'시리우스');target=pygame.Vector2(600,350)
            gadget=SiriusShot(owner,target,'gadget');moon=SiriusShot(owner,target,'moon');bomb=SiriusShot(owner,target,'bomb')
            self.assertAlmostEqual(gadget.vel.length(),325.)
            self.assertAlmostEqual(moon.vel.length(),250.)
            self.assertAlmostEqual(bomb.vel.length(),250.)
            self.assertAlmostEqual(gadget.duration,260.1/325.)
            self.assertAlmostEqual(gadget.radius,moon.radius)
        def test_full_shadow_stock_cycles(self):
            inv=ShadowInventory();spec=('셸리',False);inv.stock=[spec]*3
            for n in (1,2,3,0,1,2,3,0):
                inv.collect_spec(('더그',False));self.assertEqual(inv.hits,n);self.assertEqual(inv.stock,[spec]*3)
            inv.hits=3;inv.collect_spec(('더그',False),2);self.assertEqual(inv.hits,0)
        def test_gadget_spawn_full_stock_and_hyper(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            owner=create_fighter(300,350,0,'시리우스');enemy=create_fighter(560,350,1,'더그')
            owner.shadow_inventory.stock=[('셸리',False)]*3;owner.shadow_inventory.hits=2;owner.hyper_timer=5.;bears=[]
            for _ in range(7):SiriusShot(owner,enemy.pos,'gadget').hit(enemy,[owner,enemy],bears)
            units=owner.shadow_controller.living();self.assertEqual(len(units),6)
            self.assertFalse(bears[0].alive);self.assertEqual(units[-1].hp,7800)
            self.assertEqual(owner.shadow_inventory.hits,2);self.assertEqual(len(owner.shadow_inventory.stock),3)
            self.assertEqual(shadow_art('더그',1,0,True).get_size(),(80,80))
            self.assertEqual(shadow_art('더그',1,0,False).get_size(),(64,64))
        def test_doug_heal_charge(self):
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'엘 프리모')
            a.hp-=9600;d.super_charge=0.;d.hyper_charge=0.
            d.doug_heal(a,9600);self.assertAlmostEqual(d.super_charge,100.);self.assertAlmostEqual(d.hyper_charge,50.)
            d.super_charge=0.;d.doug_heal(a,1200);self.assertEqual(d.super_charge,0.)
            d.hp-=480;d.doug_heal(d,480,True);self.assertAlmostEqual(d.super_charge,2.5)
        def test_doug_attack_and_revival(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'셸리');e=create_fighter(360,370,1,'셸리')
            d.star=0;d.hp-=1000;a.hp-=1800;d.attack(d.pos,[],[d,a,e],[])
            self.assertEqual(d.hp,d.max_hp-1000);self.assertEqual(a.hp,a.max_hp-600);self.assertEqual(e.hp,e.max_hp-2400)
            d.super_charge=100.;d.hyper_timer=5.;a.revive_status.apply(d,True);a.hurt(100000,e)
            self.assertFalse(a.alive);self.assertTrue(revive_pending(a));a.revive_status.tick(a,2.,current_obstacles)
            self.assertTrue(a.alive);self.assertEqual(a.hp,a.max_hp);self.assertEqual(a.ammo,3);self.assertEqual(a.invulnerable_timer,0);self.assertIs(a.revive_status.link,d);self.assertEqual(d.hp,d.max_hp)
        def test_doug_homing_and_link(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            d=create_fighter(300,350,0,'더그');ally=create_fighter(470,385,0,'셸리');enemy=create_fighter(340,350,1,'셸리')
            d.hyper_timer=5.
            shot=DougHotdog(d,pygame.Vector2(580,350))
            for _ in range(100):
                if not shot.update(SIM_DT68,current_obstacles,[d,ally,enemy],[]):break
            self.assertEqual(ally.revive_status.mark,5.);self.assertEqual(enemy.revive_status.mark,0.)
            self.assertLessEqual(abs(shot.launch_heading.angle_to(shot.vel.normalize())),45.00001)
            ally.pos=pygame.Vector2(350,350);enemy.pos=pygame.Vector2(360,370);enemy.star=-1
            self.assertIs(ally.revive_status.link,d)
            d.hyper_timer=0.;d.hp-=2000;d.star=0;d.attack(d.pos,[],[d,ally,enemy],[])
            self.assertEqual(d.hp,d.max_hp-2000);self.assertEqual(enemy.hp,enemy.max_hp-2400)
            ally.revive_status.tick(ally,SIM_DT68,current_obstacles)
            self.assertIsNone(ally.revive_status.link);self.assertGreater(ally.revive_status.mark,0.)
            d.hyper_timer=5.;d.hyper_cycle+=1
            self.assertFalse(ally.revive_status.link_active(ally))
            ally.revive_status.link_on_hit(ally,d,True,0)
            self.assertIsNone(ally.revive_status.link)
        def test_doug_linked_healing1022(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'셸리')
            d.star=0;d.hp-=3000;a.hp-=3000
            d.attack(d.pos,[],[d,a],[])
            self.assertEqual(d.hp,d.max_hp-3000);self.assertEqual(a.hp,a.max_hp-1800)
            d.hyper_timer=5.
            a.revive_status.link_on_hit(a,d,True)
            a.hp=a.max_hp-3000;d.attack_cooldown=0.;d.super_charge=0.;d.hyper_charge=0.
            d.attack(d.pos,[],[d,a],[])
            self.assertEqual(d.hp,d.max_hp-1800);self.assertEqual(a.hp,a.max_hp-600)
            self.assertAlmostEqual(d.super_charge,31.25)
            a.pos=pygame.Vector2(550,350);a.hp=a.max_hp-3000;d.attack_cooldown=0.
            d.attack(d.pos,[],[d,a],[])
            self.assertEqual(d.hp,d.max_hp-1800);self.assertEqual(a.hp,a.max_hp-1800)
        def test_doug_expired_revive1023(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'셸리')
            d.hyper_timer=1.;a.revive_status.link_on_hit(a,d,True)
            a.hurt(100000);self.assertTrue(revive_pending(a))
            d.hyper_timer=0.;a.revive_status.tick(a,2.,current_obstacles)
            self.assertTrue(a.alive);self.assertIsNone(a.revive_status.link)
        def test_training_player_respawn1023(self):
            ctx=MatchContext('연습장','더그',0);p=ctx.player
            p.hurt(100000);self.assertFalse(p.alive)
            keys=pygame.key.get_pressed()
            for _ in range(719):ctx.update_combat(SIM_DT68,keys)
            self.assertFalse(p.alive);self.assertIn(p,ctx.respawn_timers)
            for _ in range(3):ctx.update_combat(SIM_DT68,keys)
            self.assertTrue(p.alive);self.assertGreater(p.rebuild_timer,0.)
            self.assertLess(p.pos.distance_to(ctx.training_spawn),1.)
            self.assertEqual(p.hp,p.max_hp)
            self.assertEqual(p.hurt(2000),0.)
            for _ in range(240):ctx.update_combat(SIM_DT68,keys)
            self.assertEqual(p.rebuild_timer,0.);self.assertGreater(p.invulnerable_timer,0.)
        def test_doug_normal_super_no_link1021(self):
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'셸리')
            a.revive_status.link_on_hit(a,d,False)
            self.assertEqual(a.revive_status.mark,5.);self.assertIsNone(a.revive_status.link)
            d.revive_status.link_on_hit(d,d,True);self.assertIsNone(d.revive_status.link)
        def test_doug_shadow(self):
            global current_obstacles
            current_obstacles=ObstacleList([]);owner=create_fighter(300,350,0,'시리우스');owner.star=1;bears=[]
            owner.shadow_controller.spawn([('더그',False)],[owner],bears,pygame.Vector2(1,0));copy=bears[0]
            self.assertEqual(copy.max_hp,6240);self.assertEqual(copy.star,-1);owner.hp-=1000
            copy.attack(owner.pos,[],[owner],bears);self.assertEqual(owner.hp,owner.max_hp-340)
            copy.hp-=500;copy.attack_cooldown=0.;copy.attack(owner.pos,[],[owner],bears);self.assertEqual(copy.hp,5740)
        def test_shadow_heal_restrictions94(self):
            global current_obstacles
            current_obstacles=ObstacleList([])
            owner=create_fighter(300,350,0,'시리우스');bears=[]
            owner.shadow_controller.spawn([('에드거',False)],[owner],bears,pygame.Vector2(1,0))
            shadow=bears[0];shadow.hp-=1000
            before=shadow.hp
            self.assertEqual(heal_fighter(shadow,1000),0)
            self.assertEqual(overheal(shadow,1000),0)
            self.assertEqual(shadow.hp,before)
            self.assertEqual(heal_fighter(shadow,350,reason='lifesteal'),350)
            owner.shadow_controller.recall([owner],bears)
            self.assertEqual(shadow.hp,shadow.max_hp)
        def test_shelly_knockback94(self):
            self.assertAlmostEqual(shelly_knockback_duration(0),.18)
            self.assertAlmostEqual(shelly_knockback_duration(30),.18)
            self.assertGreater(shelly_knockback_duration(100),shelly_knockback_duration(200))
            self.assertAlmostEqual(shelly_knockback_duration(230.1),.036)
        def test_training_lane94(self):
            ctx=MatchContext('연습장','더그',0)
            shooter,ally=ctx.fighters[-2:];player=ctx.player
            self.assertIsInstance(shooter,SupportTrainingRobot);self.assertEqual(ally.team,0)
            self.assertEqual(len(ctx.fighters),6)
            for _ in range(240):shooter.tick_target(SIM_DT68)
            self.assertEqual(len(ctx.projectiles),1)
            shot=ctx.projectiles.pop();player.pos=pygame.Vector2(255,350)
            player.gear_shield=0.;player.invulnerable_timer=0.;before=player.hp
            for _ in range(120):
                if not shot.update(SIM_DT68,ctx.obstacles,ctx.fighters,ctx.bears):break
            self.assertEqual(player.hp,before-2000);self.assertEqual(ally.hp,ally.max_hp)
            player.pos=pygame.Vector2(500,350);shot=TrainingShot(shooter,ally.pos)
            for _ in range(120):
                if not shot.update(SIM_DT68,ctx.obstacles,ctx.fighters,ctx.bears):break
            self.assertEqual(ally.hp,ally.max_hp-2000)
            player.doug_heal(ally,1200);self.assertEqual(ally.hp,ally.max_hp-800)
            player.pos=pygame.Vector2(480,350);hotdog=DougHotdog(player,ally.pos)
            for _ in range(120):
                if not hotdog.update(SIM_DT68,ctx.obstacles,ctx.fighters,ctx.bears):break
            self.assertEqual(ally.revive_status.mark,5.)
            ally.hurt(100000,shooter);self.assertTrue(revive_pending(ally))
            ctx.update_combat(SIM_DT68,pygame.key.get_pressed());self.assertFalse(ally.alive)
            ally.revive_status.tick(ally,2.,ctx.obstacles);self.assertTrue(ally.alive)
        def test_devices94(self):
            global current_obstacles,current_totems
            current_obstacles=ObstacleList([])
            owner=create_fighter(300,350,0,'스타 노바');enemy=create_fighter(350,350,1,'더그')
            field=StarNovaField(owner);totem=Totem((350,380),0,owner);current_totems=[field,totem]
            self.assertEqual(field.hurt(1000,owner),0)
            damage_devices_area(enemy,enemy.pos,100,2400)
            self.assertEqual(field.hp,600);self.assertFalse(totem.alive)
            damage_devices_area(enemy,enemy.pos,100,2400);self.assertFalse(field.alive)
        def test_big_game96(self):
            f=create_fighter(300,350,1,'더그');make_big(f)
            self.assertEqual(f.max_hp,184000);self.assertEqual(f.hp,184000)
            self.assertEqual(attack_scale(f),1.8);self.assertEqual(charge_scale(f),.5)
            self.assertAlmostEqual(meg_reload(f),.6);self.assertEqual(summon_scale(f),1.5)
            self.assertAlmostEqual(knockback_scale(f),.3);self.assertAlmostEqual(slow_scale(f,.5),.75)
            f.hp-=1000;self.assertEqual(heal_fighter(f,480),48)
            ordinary=create_fighter(300,350,0,'더그');self.assertEqual(attack_scale(ordinary),1.)
        def test_raid_stage96(self):
            for i,t in enumerate(BOSS_STAGE_TIMES):
                self.assertEqual(raid_stage(t,18),i)
                if i:self.assertEqual(raid_stage(t-.01,18),i-1)
            self.assertEqual(raid_stage(999,0),0);self.assertEqual(raid_stage(999,5),3)
        def test_safe_size96(self):
            o=safe_object(0,(300,350),40000)
            self.assertEqual(o['rect'].size,(60,60));self.assertEqual(o['hp'],40000)
        def test_ai_bans96(self):
            snapshot=dict(settings)
            try:
                settings['ban_enemy']=['셸리'];settings['ban_ally']=[]
                set_team_bot70('enemy',0,'셸리','바스켓 브롤')
                self.assertNotEqual(team_bot_name('enemy',0,set(),3,'바스켓 브롤'),'셸리')
                self.assertEqual(team_slots70('enemy','바스켓 브롤')[0],'셸리')
                self.assertEqual(len(team_layout70('빅 게임')),6)
                settings['ban_enemy']=list(NAMES[:-1])
                self.assertFalse(toggle_ban('enemy',NAMES[-1]))
                self.assertEqual(random_bot_name('enemy',set(NAMES)),NAMES[-1])
            finally:
                settings.clear();settings.update(snapshot)
        def test_basket100(self):
            configure_world('바스켓 브롤');ball=BasketBall()
            try:
                self.assertEqual(ball.radius,14)
                self.assertEqual(ball.shot_spec(False),(150.,1.2))
                self.assertEqual(ball.shot_spec(True),(200.1,.7))
                self.assertAlmostEqual(ball.travel(),(ARENA.height/2-55)/2)
                self.assertAlmostEqual((ball.rim_at(0,.0001).y-ball.rim_at(0,0).y)/.0001,45.,places=4)
                self.assertAlmostEqual(ball.altitude(ball.crossing()),BASKET_RIM_HEIGHT)
                self.assertEqual(ball.rim_at(0,0).y,ARENA.centery)
                # Aim a valid shot, and then a deliberate miss. No auto score.
                for miss in (False,True):
                    ball=BasketBall();cross=ball.crossing();reach,dur=ball.shot_spec(False)
                    target=ball.rim_at(1,dur*cross);start=target-pygame.Vector2(reach*cross,0)
                    if miss:start.y+=80
                    f=create_fighter(start.x,start.y,0,'셸리',True);ball.owner=f
                    ball.kick(f,f.pos+pygame.Vector2(100,0));self.assertEqual(f.ammo,2)
                    for _ in range(150):
                        ball.update([],SIM_DT68,[])
                        if ball.goal_reached():break
                    self.assertEqual(ball.goal_reached(),not miss)
            finally:configure_world('브롤 볼')
        def test_tuning100(self):
            self.assertEqual(set(BRAWLERS),set(RELOAD));self.assertEqual(set(BRAWLERS),set(HYPER))
            self.assertEqual(set(BRAWLERS),set(GADGET_COOLDOWNS))
            self.assertEqual(DOUG_HEAL_CHARGE,100/9600)
            self.assertEqual(BOSS_STAGE_TIMES,(0,80,160,230,300))
        def test_showdown102(self):
            global active_mode
            old=active_mode;active_mode='쇼다운';configure_world(active_mode)
            try:
                self.assertEqual(ARENA.size,(1800,1800))
                self.assertEqual([storm_rings73(active_mode,t) for t in (0,19.99,20,25,60,165)],[0,0,1,2,9,30])
                self.assertEqual([cube_drop_count(i) for i in range(7)],[1,1,1,2,2,3,3])
                f=create_fighter(300,350,0,'셸리',True);hp=f.hp;d=f.damage
                for _ in range(3):grant_showdown_cube(f)
                self.assertEqual(f.hp,hp+1200);self.assertEqual(f.max_hp,hp+1200);self.assertEqual(f.damage,d);self.assertAlmostEqual(attack_scale(f),1.3)
                obs=ObstacleList(create_map(active_mode));self.assertEqual(len(showdown_boxes(obs,[])),20)
                pts=[showdown_spawn(i,10) for i in range(10)]
                self.assertGreater(min(a.distance_to(b) for i,a in enumerate(pts) for b in pts[i+1:]),300)
                f.hp=1;f.ammo=0;f.gadget_cd=8;self.assertTrue(refill_player(f));self.assertEqual((f.hp,f.ammo,f.super_charge,f.hyper_charge,f.gadget_cd),(f.max_hp,3,100,100,0))
                f.human=False;self.assertFalse(refill_player(f))
            finally:active_mode=old;configure_world('브롤 볼')
        def test_safe_burn102(self):
            global active_mode
            old=active_mode;active_mode='하이스트'
            try:
                f=create_fighter(300,350,0,'엘 프리모');o=safe_object(1,(300,350),10000)
                apply_safe_burn(o,f,4.)
                for _ in range(480):tick_safe_burns([o],1/120)
                self.assertEqual(o['hp'],8200)
                o['shield']=3.;apply_safe_burn(o,f,1.);tick_safe_burns([o],1.);self.assertEqual(o['hp'],8200)
            finally:active_mode=old
        def test_cube_modes103(self):
            global active_mode
            for mode in CUBE_MODES:
                active_mode=mode
                f=create_fighter(300,350,0,'셸리');base=f.damage;hp=f.max_hp
                for _ in range(5):grant_showdown_cube(f)
                self.assertEqual(f.damage,base);self.assertEqual(f.max_hp,hp+2000)
                self.assertAlmostEqual(attack_scale(f),1.5)
        def test_heal_credit103(self):
            d=create_fighter(300,350,0,'더그');a=create_fighter(350,350,0,'셸리')
            a.hp-=2000;self.assertEqual(d.doug_heal(a,1200),1200)
            self.assertEqual(d.stat_heal,1200);self.assertEqual(a.stat_heal,0)
        def test_draw_reward103(self):
            global active_mode
            import copy
            snap=copy.deepcopy(profile);active_mode='브롤 볼';f=create_fighter(300,350,0,'셸리')
            try:
                before=profile['brawlers'][f.name]['trophies'];apply_match_reward(f,'무승부!')
                self.assertEqual(profile['brawlers'][f.name]['trophies'],before)
                f.team=1;self.assertTrue(match_won(f,'레드 팀 승리!'));self.assertFalse(match_won(f,'블루 팀 승리!'))
            finally:profile.clear();profile.update(snap)
        def test_big_meg_charge103(self):
            f=create_fighter(300,350,1,'메그');make_big(f);meg_break(f,voluntary=True)
            self.assertEqual(f.hp,big_health(4800));meg_tick(f,6.,[])
            self.assertAlmostEqual(f.super_charge,50.)
        def test_multiple_doug_links103(self):
            d=create_fighter(300,350,0,'더그');d2=create_fighter(310,350,0,'더그');a=create_fighter(350,350,0,'셸리')
            d.hyper_timer=d2.hyper_timer=5.;a.revive_status.link_on_hit(a,d,True);a.revive_status.link_on_hit(a,d2,True)
            self.assertTrue(a.revive_status.link_active(a,d));self.assertTrue(a.revive_status.link_active(a,d2))
            d.hyper_timer=0.;a.revive_status.tick(a,.01,ObstacleList([]))
            self.assertFalse(a.revive_status.link_active(a,d));self.assertTrue(a.revive_status.link_active(a,d2))
        def test_projectile_priority103(self):
            global active_mode,active_objectives,current_obstacles
            active_mode='하이스트';current_obstacles=ObstacleList([])
            f=create_fighter(300,350,0,'셸리');e=create_fighter(350,350,1,'더그');o=safe_object(1,(405,350),80000)
            active_objectives=[o];e.invulnerable_timer=0.;set_gears(e,());e.star=-1
            shot=Projectile(f,f.pos,0,6000,500,WHITE,5)
            self.assertFalse(shot.update(.03,current_obstacles,[f,e],[]));self.assertEqual(o['hp'],80000);self.assertEqual(e.hp,e.max_hp-500)
        def test_duo_pending_timer103(self):
            a=create_fighter(300,350,0,'더그');b=create_fighter(350,350,0,'셸리')
            a.alive=b.alive=False;b.revive_status.pending=1.;timers={a:7.}
            update_duo_respawns([a,b],timers,.5,ObstacleList([]));self.assertEqual(timers[a],7.)
            b.revive_status.pending=0.;update_duo_respawns([a,b],timers,.5,ObstacleList([]));self.assertNotIn(a,timers)
        def test_rumble_queue103(self):
            ctx=MatchContext('로보 럼블','더그',0);rules=ctx.extra_rules
            for i in range(100):
                ctx.elapsed=i*12.;rules.tick(ctx,SIM_DT68)
                self.assertLessEqual(rules.robot_count(ctx),18);self.assertLessEqual(len(rules.queue),19)
            self.assertEqual(rules.robot_count(ctx),18)
            for f in ctx.fighters:
                if getattr(f,'pve_robot',False):f.alive=False
            ctx.elapsed+=1.;rules.tick(ctx,SIM_DT68);self.assertGreater(rules.robot_count(ctx),0)
        def test_chester_roster_and_bells111(self):
            self.assertIn('체스터',NAMES);self.assertEqual(shadow_spec(create_fighter(300,350,0,'체스터')),('체스터',False))
            f=create_fighter(300,350,0,'체스터');f.star=0;f.chester_super=0;shots=[]
            f.attack((500,350),shots,[f],[]);self.assertEqual(len(shots),1);self.assertEqual(shots[0].damage,2010)
            f.attack_cooldown=0.;f.hyper_timer=5.;f.chester_stack=4;f.attack((500,350),shots,[f],[]);self.assertEqual(len(shots),9)
            self.assertEqual(f.chester_stack,1);self.assertEqual(chester_angles(4,True)[-1]-chester_angles(4,True)[0],81.)
        def test_chester_charge111(self):
            f=create_fighter(300,350,0,'체스터');chester_charge(f,15.075,15.075*.3)
            self.assertAlmostEqual(f.super_charge,19.5975);self.assertAlmostEqual(f.hyper_charge,4.221)
        def test_chester_traps111(self):
            f=create_fighter(300,350,0,'체스터');a,b=chester_trap_pair(f,(450,350),ObstacleList([]))
            self.assertAlmostEqual(f.pos.distance_to(a),f.pos.distance_to(b));self.assertGreaterEqual(a.distance_to(b),24.)
            self.assertTrue(20-1e-6<=abs((a-f.pos).angle_to(b-f.pos))<=40+1e-6)
        def test_safe_full_hit111(self):
            o=safe_object(1,(350,350),80000,True);damage_objective(o,24000);self.assertEqual(o['hp'],56000);self.assertEqual(o['shield'],3.)
            damage_objective(o,5000);self.assertEqual(o['hp'],56000)
            o['shield']=0;damage_objective(o,56000);self.assertEqual(o['hp'],0)
        def test_chester_114_field_and_snapshot(self):
            global current_new_shots,active_objectives
            f=create_fighter(300,350,0,'체스터');f.hyper_timer=5.
            scale=chester_snapshot(f);f.hyper_timer=0.
            self.assertAlmostEqual(chester_raw(f,3200.,scale),3360.)
            self.assertAlmostEqual(chester_raw(f,580.,scale),609.)
            self.assertAlmostEqual(chester_raw(f,320.,scale),336.)
            current_new_shots=[];active_objectives=[]
            for enhanced in (False,True):
                f.hyper_timer=5. if enhanced else 0.
                bomb=ChesterBomb(f,f.pos+pygame.Vector2(90,0),enhanced)
                self.assertAlmostEqual(bomb.duration,31/30)
                for _ in range(round(CHESTER_BOMB_FLIGHT*120)-1):self.assertTrue(bomb.update(1/120,[],[f],[]))
                self.assertFalse(bomb.update(1/120,[],[f],[]))
            self.assertEqual(hyper_duration(f),7.)
            self.assertIn('지속시간 +2초',HYPER['체스터'][3])
            current_new_shots.clear()
            delayed=ChesterDelayedField(f,f.pos,scale)
            self.assertFalse(hit_objective(delayed,[{'hp':1}],[],.1))
            self.assertTrue(delayed.update(.99,[],[f],[]))
            self.assertFalse(delayed.update(.01,[],[f],[]))
            field=current_new_shots[0];self.assertEqual((field.life,field.ticks,field.style),(4.,4,'hyper'))
            for _ in range(3):self.assertTrue(field.update(1.,[],[f],[]))
            self.assertFalse(field.update(1.,[],[f],[]));self.assertEqual(field.ticks,0)
            self.assertEqual(ChesterField(f,f.pos,1.).ticks,10)
            f.fixed_slow_left=1.;self.assertAlmostEqual(fixed_speed(f,f.speed),350/6)
        def test_chester_round_cloud114(self):
            for frame in (0,3,7,11,14):
                img=chester_round_cloud_art(180,frame);bounds=img.get_bounding_rect(min_alpha=8)
                self.assertEqual(img.get_size(),(361,361))
                self.assertLessEqual(abs(bounds.w-bounds.h),1)
                self.assertEqual(img.get_at((0,0)).a,0)
                self.assertIs(img,chester_round_cloud_art(180,frame))
        def test_ai_corner_and_poison114(self):
            global active_fighters,current_obstacles
            configure_world('브롤 볼');current_obstacles=ObstacleList([])
            storm_state['rings']=0
            for x,y in ((ARENA.left+25,ARENA.top+25),(ARENA.right-25,ARENA.top+25),(ARENA.left+25,ARENA.bottom-25),(ARENA.right-25,ARENA.bottom-25)):
                f=create_fighter(x,y,0,'셸리');f.hp=1000
                e=create_fighter(ARENA.centerx,ARENA.centery,1,'체스터')
                active_fighters=[f,e]
                q=cover68(f,e,current_obstacles)
                self.assertIsNotNone(q);self.assertGreater(_corner_distance68(q),_corner_distance68(f.pos)+25)
            f=create_fighter(300,350,0,'셸리');e=create_fighter(420,350,1,'체스터');active_fighters=[f,e]
            f.invulnerable_timer=0.;f.respawn_protection=0.
            poison=ChesterPoison(e,f,580.,1.,7,purple=True)
            self.assertIsNone(candy_escape68(f,[poison],current_obstacles,e))
            field=ChesterField(e,f.pos,1.,style='hyper');goal=candy_escape68(f,[field],current_obstacles,e)
            self.assertIsNotNone(goal);self.assertGreater(goal.distance_to(field.pos),50)
            shots=[];f._storm_steering=True
            try:opportunistic_attack(f,[f,e],[],current_obstacles,shots,e)
            finally:f._storm_steering=False
            self.assertGreater(len(shots),0)
        def test_finish_delay125(self):
            from unittest.mock import patch
            ctx=MatchContext.__new__(MatchContext);ctx.game_over=True;ctx.finished_at125=5000
            with patch.object(pygame.time,'get_ticks',return_value=5999):self.assertFalse(ctx.result_ready125())
            with patch.object(pygame.time,'get_ticks',return_value=6000):self.assertTrue(ctx.result_ready125())
            ctx.game_over=False;self.assertFalse(ctx.result_ready125())
        def test_safe_storm_movement125(self):
            configure_world('쇼다운');storm_state['rings']=2
            try:
                f=create_fighter(ARENA.left+65,ARENA.centery,0,'셸리')
                self.assertFalse(storm_contains73(f.pos));self.assertIsNone(storm_escape73(f,[]))
                f.pos.x=ARENA.left+25;self.assertIsNotNone(storm_escape73(f,[]))
            finally:storm_state['rings']=0
        def test_hazard_detour125(self):
            configure_world('브롤 볼');storm_state['rings']=0
            f=create_fighter(300,350,0,'셸리');e=create_fighter(420,350,1,'체스터')
            f.invulnerable_timer=0.;field=ChesterField(e,e.pos,1.,style='hyper');f._tactic_shots68=[field]
            q=safe_approach125(f,e.pos,[])
            self.assertGreater(q.distance_to(f.pos),1.);self.assertNotEqual(q.y,f.pos.y)
            self.assertEqual(_hazard_depth68(q,tuple(_candy_hazards68(f,[field]))),0.)
            f._tactic_shots68=[];self.assertEqual(safe_approach125(f,e.pos,[]),e.pos)
        def test_storm_damage126(self):
            from unittest.mock import patch
            f=create_fighter(300,350,0,'셸리');f.invulnerable_timer=0.
            with patch.object(sys.modules[__name__],'storm_contains73',return_value=True):
                hp=f.hp
                for _ in range(240):tick_storm_damage126([f],1/120)
                self.assertEqual(hp-f.hp,1000)
                for _ in range(24):tick_storm_damage126([f],1/120)
                self.assertEqual(hp-f.hp,1200)
            with patch.object(sys.modules[__name__],'storm_contains73',return_value=False):tick_storm_damage126([f],1/120)
            self.assertEqual(f._storm_ticks126,0)
        def test_result126(self):
            from types import SimpleNamespace
            for team in (0,1):
                f=SimpleNamespace(team=team)
                for label,winner in [('레드 승리!',1),('레드 팀 최종 승리!',1),('블루 팀 승리!',0),('블루 승리!',0),('블루 팀 최종 승리!',0)]:
                    self.assertEqual(match_won(f,label),team==winner)
                self.assertFalse(match_won(f,'무승부'))
        def test_surge127(self):
            global current_new_shots,current_obstacles,active_objectives
            configure_world('브롤 볼');current_obstacles=ObstacleList([]);current_new_shots=[];active_objectives=[]
            f=create_fighter(300,350,0,'서지');f.star=0
            self.assertAlmostEqual(f.speed,70.5)
            for stage in range(1,4):
                f.super_charge=100.;f.use_super(f.pos,current_new_shots,[f],[]);f.update(.75,current_new_shots);f.resolve_super_landing([f],[])
                self.assertEqual(f.surge_stage,stage);self.assertAlmostEqual(f.speed,85.5)
            self.assertAlmostEqual(f.attack_range,260.1)
            f.hyper_timer=7.;f.ammo=3;f.attack_cooldown=0.;f.attack(f.pos+pygame.Vector2(100,0),current_new_shots,[f],[])
            self.assertEqual(f.ammo,2);f.update(.125,current_new_shots)
            self.assertEqual(len(current_new_shots),2);self.assertAlmostEqual(current_new_shots[1].damage,1239.)
            reset_127(f);self.assertEqual(f.surge_stage,0)
        def test_damian127(self):
            global current_new_shots,current_obstacles,active_objectives,current_totems
            configure_world('브롤 볼');current_obstacles=ObstacleList([]);current_new_shots=[];active_objectives=[];current_totems=[]
            f=create_fighter(300,350,0,'데미안');a=create_fighter(350,345,1,'니타');b=create_fighter(350,355,1,'셸리')
            f.star=-1;f.attack(a.pos,current_new_shots,[f,a,b],[]);punch=current_new_shots.pop();self.assertEqual(f.damian_hits,0)
            self.assertTrue(punch.update(.02,current_obstacles,[f,a,b],[]));self.assertEqual(a.hp,a.max_hp)
            self.assertFalse(punch.update(.13,current_obstacles,[f,a,b],[]));self.assertEqual(f.damian_hits,2)
            f.attack_cooldown=0.;f.attack(a.pos,current_new_shots,[f,a,b],[]);self.assertEqual(f.damian_hits,0);self.assertEqual(len(f.damian_marks),2)
            self.assertAlmostEqual(f.damian_fast,1.5);self.assertAlmostEqual(a.knockback_timer,120/420)
            f.super_charge=100.;f.use_super(f.pos,current_new_shots,[f,a,b],[]);f.update(1.,current_new_shots);f.resolve_super_landing([f,a,b],[])
            self.assertEqual(len(current_totems),10);self.assertTrue(all(d.hp==1500 for d in current_totems))
            a._prev68=f.pos+pygame.Vector2(125,0);a.pos=f.pos+pygame.Vector2(140,0);a.invulnerable_timer=0.;hp=a.hp
            tick_damian127([f,a],[],current_obstacles,1/120);self.assertEqual(hp-a.hp,800.);self.assertFalse(current_totems[0].alive);self.assertAlmostEqual(a.lift_timer,.5)
        def test_damian_rect129(self):
            p=pygame.Vector2(300,350);h=pygame.Vector2(1,0)
            self.assertTrue(damian_rect_hit129(p,h,p+pygame.Vector2(5,29),0,10))
            self.assertFalse(damian_rect_hit129(p,h,p+pygame.Vector2(5,31),0,10))
            self.assertFalse(damian_rect_hit129(p,h,p+pygame.Vector2(50,0),0,10))
            self.assertTrue(damian_rect_hit129(p,h,p+pygame.Vector2(50,29),0,80.1))
            self.assertFalse(damian_rect_hit129(p,h,p+pygame.Vector2(84.1,34),5,80.1))
            self.assertTrue(damian_rect_hit129(p,h.rotate(90),p+pygame.Vector2(29,50),0,80.1))
        def test_atomic_save(self):
            path=PROFILE.with_name('test_atomic.json')
            ProfileStore.write(path,{'coins':10})
            ProfileStore.write(path,{'coins':20})
            self.assertEqual(ProfileStore.read(path,dict),{'coins':20})
            path.write_text('{',encoding='utf-8')
            self.assertEqual(ProfileStore.read(path,dict),{'coins':10})
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(EngineTests))
    pygame.quit()
    return 0 if result.wasSuccessful() else 1

# ===== src/core/launch.py =====
if __name__=='__main__':
    if _SELF_TEST:sys.exit(run_self_tests())
    main()
