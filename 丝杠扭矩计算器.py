# -*- coding: utf-8 -*-
"""
丝杠驱动扭矩计算器  ——  真空腔外丝杠 / 波纹管穿壁 / 垂直运动
输入受力参数，自动计算轴向推力 F、电机扭矩 T、转速 n、功率 P，
支持滚珠丝杠与梯形丝杠切换，并给出自锁与抱闸选型建议。

纯 Python 标准库实现（tkinter），无需安装任何第三方依赖。
"""

import math
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime

__version__ = 'V1.3'
__author__ = '陈杰'
__contact__ = '13764670345'


# ----------------------------------------------------------------------------
# 核心计算（纯函数，便于测试与复用）
# ----------------------------------------------------------------------------

def _f(value, default=0.0):
    """把字符串安全地转成小数，空串或非数字返回默认值。"""
    try:
        return float(str(value).strip())
    except (ValueError, TypeError):
        return default


def compute(p):
    """
    p: dict，包含所有输入参数。
    返回 dict：分力明细、合成推力、扭矩、转速、功率、自锁判断、建议。
    """
    m = _f(p['m'])
    g = _f(p['g'], 9.81)
    a = _f(p['a'])
    v = _f(p['v'])
    Dm = _f(p['Dm'])
    dP = _f(p['dP'], 101.3)
    k = _f(p['k'])
    x = _f(p['x'])
    lead = _f(p['lead'])
    eta = _f(p['eta'])
    mu = _f(p['mu'])
    N_raw = str(p['N']).strip()
    N = _f(N_raw) if N_raw else m * g
    K = _f(p['K'], 2.0)
    d2 = _f(p['d2'])
    up = (p['case'] == '向上提升')

    # --- 各分力大小 ---
    F_grav = m * g                                   # 重力 N
    A_bellows = math.pi * (Dm / 1000.0) ** 2 / 4.0   # 波纹管有效面积 m^2
    F_press = dP * 1000.0 * A_bellows                 # 压差力 N (dP: kPa)
    F_elast = k * x                                  # 弹性力 N (k:N/mm, x:mm)
    F_fric = mu * N                                  # 摩擦 N
    F_inert = m * a                                  # 惯性 N

    # --- 方向判定：沿运动方向，阻力为正、助力为负 ---
    rows = []

    def add(name, value, resist):
        rows.append({'name': name, 'value': value, 'resist': bool(resist)})

    add('重力  m·g', F_grav, up)                       # 提升=阻力，返回=助力

    press_down = (p['chamber'] == '腔体在下方')
    # 提升：腔在下→压差向下→阻力；返回时反号
    add('压差  ΔP·A', F_press, press_down if up else not press_down)

    comp = (p['elastic_dir'] == '提升时压缩')
    # 提升：压缩→弹性反力向下→阻力；返回时反号
    add('弹性  k·x', F_elast, comp if up else not comp)

    add('摩擦  μ·N', F_fric, True)                     # 恒阻力
    add('惯性  m·a', F_inert, True)                    # 加速段阻力

    resist_sum = sum(r['value'] for r in rows if r['resist'])
    assist_sum = sum(r['value'] for r in rows if not r['resist'])
    F = resist_sum - assist_sum                       # 电机需克服的合成轴向推力

    eff = eta if eta > 0 else 1.0
    # 逆效率近似：eta_rev = 2 - 1/eta；<=0 表示轴向力无法反驱（自锁）
    eta_rev = 2.0 - 1.0 / eff if eff > 0 else -1.0
    lam = math.degrees(math.atan(lead / (math.pi * d2))) if (d2 > 0 and lead > 0) else None
    lead_m = lead / 1000.0                             # m/rev
    n = (v / lead * 60.0) if lead > 0 else 0.0         # rpm
    omega = (v / lead) * 2.0 * math.pi if lead > 0 else 0.0   # rad/s

    # --- 自锁判断（以逆效率为准，导程角作为佐证，二者一致） ---
    if p['screw_type'] == '滚珠丝杠':
        lock = '不自锁'
        lock_detail = '滚珠丝杠效率高、反向可驱动，垂直轴断电后负载会下滑，必须配抱闸。'
        self_locking = False
    else:
        self_locking = eta_rev <= 0.001
        if lam is not None:
            rho = math.degrees(math.atan(math.tan(math.radians(lam)) / eff)) - lam
            if self_locking:
                lock = '可自锁'
                lock_detail = ('逆效率 %.3f ≤ 0，导程角 %.2f° < 摩擦角 %.2f°；'
                               '轴向力反驱不动丝杠，负载不会自走。' % (eta_rev, lam, rho))
            else:
                lock = '不可自锁'
                lock_detail = ('逆效率 %.3f > 0，导程角 %.2f° ≥ 摩擦角 %.2f°；'
                               '轴向力可反驱，负载会自走，必须加抱闸。' % (eta_rev, lam, rho))
        else:
            lock = '可自锁' if self_locking else '不可自锁'
            lock_detail = ('按效率 η=%.2f 判定 %s（未填丝杠中径，未做导程角定量校核）。'
                           % (eff, lock))

    # --- 三种工况的扭矩与功率 ---
    F_fall = max(-F, 0.0)                              # 净自走力（向下）
    if F >= 0:
        mode = 'drive'                                 # 电机正功驱动
        T_drive = F * lead_m / (2.0 * math.pi * eff)
        T_brake = 0.0
        P_drive = F * (v / 1000.0) / max(eff, 0.01)
        P_brake = 0.0
    elif not self_locking:
        mode = 'brake'                                 # 负载反驱，电机制动
        T_drive = 0.0
        T_brake = F_fall * lead_m * eta_rev / (2.0 * math.pi)
        P_drive = 0.0
        P_brake = F_fall * (v / 1000.0) * eta_rev
    else:
        mode = 'selflock'                              # 自锁保持；主动下降需正功
        T_drive = F_fall * lead_m / (2.0 * math.pi * eff)
        T_brake = 0.0
        P_drive = F_fall * (v / 1000.0) / max(eff, 0.01)
        P_brake = 0.0

    # 主扭矩/功率随工况取对应的量（用于卡片与选型）
    T = T_drive if mode != 'brake' else T_brake
    P_watt = P_drive if mode != 'brake' else P_brake
    P_kw = P_watt / 1000.0
    T_safe = T * K

    # --- 抱闸保持力矩估算（断电静载，重力+压差+弹性，忽略摩擦助力）---
    F_static = F_grav + F_press + F_elast
    T_hold = F_static * lead / (2.0 * math.pi * 1000.0) * 1.5   # η≈1 保守

    return {
        'rows': rows,
        'resist_sum': resist_sum,
        'assist_sum': assist_sum,
        'F': F,
        'F_fall': F_fall,
        'mode': mode,
        'self_locking': self_locking,
        'eta_rev': eta_rev,
        'lam': lam,
        'T': T,
        'T_drive': T_drive,
        'T_brake': T_brake,
        'T_safe': T_safe,
        'n': n,
        'omega': omega,
        'P_watt': P_watt,
        'P_kw': P_kw,
        'P_drive': P_drive,
        'P_brake': P_brake,
        'lock': lock,
        'lock_detail': lock_detail,
        'T_hold': T_hold,
        'F_press': F_press,
        'F_elast': F_elast,
        'F_grav': F_grav,
        'A_bellows': A_bellows,
    }


# ----------------------------------------------------------------------------
# 界面
# ----------------------------------------------------------------------------

DEFAULTS = {
    'm': '20', 'g': '9.81', 'a': '1.0', 'v': '20',
    'Dm': '40', 'dP': '101.3', 'k': '3', 'x': '20',
    'lead': '5', 'eta': '0.9', 'mu': '0.05', 'N': '',
    'K': '2', 'd2': '', 'case': '向上提升',
    'chamber': '腔体在下方', 'elastic_dir': '提升时压缩',
    'screw_type': '滚珠丝杠',
}

ETAS = {'滚珠丝杠': '0.9', '梯形丝杠': '0.45'}


class App:
    def __init__(self, root):
        self.root = root
        root.title('丝杠扭矩计算器 %s  ·  真空腔外 / 波纹管 / 垂直运动' % __version__)
        root.geometry('1080x950')
        root.minsize(1000, 850)

        self.vars = {key: tk.StringVar(value=val) for key, val in DEFAULTS.items()}
        self._build_style()
        self._build_ui()

    def _build_style(self):
        st = ttk.Style()
        self.font_normal = ('Microsoft YaHei UI', 10)
        self.font_title = ('Microsoft YaHei UI', 13, 'bold')
        self.font_big = ('Microsoft YaHei UI', 16, 'bold')
        for name in ('TLabel', 'TButton', 'TEntry', 'TLabelframe.Label', 'TCheckbutton'):
            st.configure(name, font=self.font_normal)
        st.configure('Title.TLabel', font=self.font_title)
        st.configure('Big.TLabel', font=self.font_big)
        st.configure('Good.TLabel', font=self.font_normal, foreground='#0a7d30')
        st.configure('Warn.TLabel', font=self.font_normal, foreground='#c0392b')
        st.configure('Hint.TLabel', font=('Microsoft YaHei UI', 9), foreground='#666666')

    # ---------- 布局 ----------
    def _build_ui(self):
        main = ttk.Frame(self.root, padding=12)
        main.pack(fill='both', expand=True)

        head = ttk.Frame(main)
        head.pack(fill='x')
        ttk.Label(head, text='丝杠驱动扭矩计算', style='Title.TLabel').pack(side='left')
        ttk.Label(head, text='作者：%s  %s    版本：%s' % (__author__, __contact__, __version__),
                  style='Hint.TLabel').pack(side='right')
        ttk.Label(main, text='丝杠在真空腔外 · 波纹管穿壁密封 · 负载垂直运动',
                  foreground='#666666').pack(anchor='w', pady=(0, 10))

        paned = ttk.PanedWindow(main, orient='horizontal')
        paned.pack(fill='both', expand=True)

        left = ttk.Frame(paned, padding=(0, 0, 8, 0))
        right = ttk.Frame(paned, padding=(8, 0, 0, 0))
        paned.add(left, weight=1)
        paned.add(right, weight=1)

        self._build_inputs(left)
        self._build_outputs(right)

    def _field(self, parent, row, label, key, unit='', width=12):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        ttk.Entry(parent, textvariable=self.vars[key], width=width,
                  justify='right').grid(row=row, column=1, sticky='e', pady=2)
        if unit:
            ttk.Label(parent, text=unit).grid(row=row, column=2, sticky='w', padx=(5, 0), pady=2)

    def _combo(self, parent, row, label, key, values, width=14):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky='w', pady=2)
        cb = ttk.Combobox(parent, textvariable=self.vars[key], values=values,
                          width=width, state='readonly')
        cb.grid(row=row, column=1, columnspan=2, sticky='w', pady=2)
        return cb

    def _build_inputs(self, parent):
        # 1 负载与运动
        f1 = ttk.LabelFrame(parent, text='1  负载与运动', padding=10)
        f1.pack(fill='x', pady=(0, 8))
        self._field(f1, 0, '负载质量 m', 'm', 'kg')
        self._field(f1, 1, '重力加速度 g', 'g', 'm/s²')
        self._field(f1, 2, '加速度 a', 'a', 'm/s²')
        self._field(f1, 3, '目标速度 v', 'v', 'mm/s')

        # 2 真空与波纹管
        f2 = ttk.LabelFrame(parent, text='2  真空与波纹管', padding=10)
        f2.pack(fill='x', pady=(0, 8))
        self._field(f2, 0, '波纹管中径 Dm', 'Dm', 'mm')
        self._field(f2, 1, '腔内外压差 ΔP', 'dP', 'kPa')
        self._field(f2, 2, '波纹管刚度 k', 'k', 'N/mm')
        self._field(f2, 3, '行程末端压缩量 x', 'x', 'mm')
        ttk.Label(f2, style='Hint.TLabel',
                  text='提示：k 请查供应商样本/刚度曲线；φ20–40 焊接波纹管典型 1.5~6 N/mm'
                  ).grid(row=4, column=0, columnspan=3, sticky='w', pady=(6, 0))

        # 3 传动参数
        f3 = ttk.LabelFrame(parent, text='3  传动参数', padding=10)
        f3.pack(fill='x', pady=(0, 8))
        cb = self._combo(f3, 0, '丝杠类型', 'screw_type', ['滚珠丝杠', '梯形丝杠'])
        cb.bind('<<ComboboxSelected>>', self._on_screw_change)
        self._field(f3, 1, '导程 P', 'lead', 'mm/rev')
        self._field(f3, 2, '传动效率 η', 'eta', '')
        self._field(f3, 3, '导轨摩擦系数 μ', 'mu', '')
        self._field(f3, 4, '法向力 N（空=mg）', 'N', 'N')
        self._field(f3, 5, '安全系数 K', 'K', '')
        self._field(f3, 6, '丝杠中径 d2（可选）', 'd2', 'mm')

        # 4 工况
        f4 = ttk.LabelFrame(parent, text='4  工况', padding=10)
        f4.pack(fill='x', pady=(0, 8))
        self._combo(f4, 0, '计算工况', 'case', ['向上提升', '向下返回'])
        self._combo(f4, 1, '真空腔位置', 'chamber', ['腔体在下方', '腔体在上方'])
        self._combo(f4, 2, '弹性力方向', 'elastic_dir', ['提升时压缩', '提升时拉伸'])

        # 按钮
        bf = ttk.Frame(parent)
        bf.pack(fill='x')
        ttk.Button(bf, text='开始计算', command=self.on_calc).pack(side='left', padx=(0, 6))
        ttk.Button(bf, text='导出计算书', command=self.on_export).pack(side='left', padx=(0, 6))
        ttk.Button(bf, text='复制结果', command=self.on_copy).pack(side='left')
        ttk.Button(bf, text='恢复默认', command=self.on_reset).pack(side='right')

    def _build_outputs(self, parent):
        # 结果卡片
        cards = ttk.LabelFrame(parent, text='计算结果', padding=12)
        cards.pack(fill='x', pady=(0, 8))
        self.lbl_F = ttk.Label(cards, text='F  =  —', style='Big.TLabel')
        self.lbl_F.pack(anchor='w')
        self.lbl_T = ttk.Label(cards, text='T  =  —', style='Big.TLabel')
        self.lbl_T.pack(anchor='w', pady=(4, 0))
        self.lbl_aux = ttk.Label(cards, text='n = —    P = —', font=self.font_normal)
        self.lbl_aux.pack(anchor='w', pady=(4, 0))
        self.lbl_safe = ttk.Label(cards, text='', font=self.font_normal)
        self.lbl_safe.pack(anchor='w', pady=(2, 0))

        # 分力明细
        tf = ttk.LabelFrame(parent, text='轴向力明细', padding=10)
        tf.pack(fill='both', expand=True, pady=(0, 8))
        cols = ('item', 'value', 'nature')
        self.tree = ttk.Treeview(tf, columns=cols, show='headings', height=7)
        self.tree.heading('item', text='分力')
        self.tree.heading('value', text='大小 (N)')
        self.tree.heading('nature', text='性质')
        self.tree.column('item', width=150, anchor='w')
        self.tree.column('value', width=100, anchor='e')
        self.tree.column('nature', width=70, anchor='center')
        self.tree.pack(fill='both', expand=True)
        self.tree.tag_configure('resist', foreground='#c0392b')
        self.tree.tag_configure('assist', foreground='#0a7d30')

        # 建议
        af = ttk.LabelFrame(parent, text='选型建议', padding=10)
        af.pack(fill='both', expand=True)
        self.txt = tk.Text(af, height=7, wrap='word', font=self.font_normal,
                           bg='#f7f7f7', relief='flat')
        self.txt.pack(fill='both', expand=True)
        self.txt.configure(state='disabled')

    # ---------- 事件 ----------
    def _on_screw_change(self, event=None):
        t = self.vars['screw_type'].get()
        self.vars['eta'].set(ETAS.get(t, '0.9'))
        if t == '梯形丝杠' and not self.vars['d2'].get().strip():
            self.vars['d2'].set('20')

    def _collect(self):
        return {key: var.get() for key, var in self.vars.items()}

    def on_calc(self, quiet=False):
        try:
            r = compute(self._collect())
        except Exception as e:
            if not quiet:
                messagebox.showerror('输入错误', '请检查输入参数是否为合法数字。\n\n%s' % e)
            return None

        # 卡片（按工况标签）
        mode_name = {'drive': '驱动', 'brake': '制动', 'selflock': '自锁保持'}[r['mode']]
        self.lbl_F.config(text='合成轴向推力  F = %.1f N  （%s）'
                               % (r['F'], '阻力主导' if r['F'] >= 0 else '助力主导·有自走趋势'))
        self.lbl_T.config(text='%s扭矩  T = %.3f N·m' % (mode_name, r['T']))
        if r['mode'] == 'brake':
            self.lbl_aux.config(text='转速 n = %.0f rpm    制动功率 = %.1f W (%.3f kW)'
                                % (r['n'], r['P_watt'], r['P_kw']))
        elif r['mode'] == 'selflock':
            self.lbl_aux.config(text='转速 n = %.0f rpm    主动下降功率 = %.1f W'
                                % (r['n'], r['P_watt']))
        else:
            self.lbl_aux.config(text='转速 n = %.0f rpm    功率 P = %.1f W (%.3f kW)'
                                % (r['n'], r['P_watt'], r['P_kw']))
        self.lbl_safe.config(text='乘安全系数后 T = %.3f N·m' % r['T_safe'])

        # 明细表
        for item in self.tree.get_children():
            self.tree.delete(item)
        for row in r['rows']:
            tag = 'resist' if row['resist'] else 'assist'
            nat = '阻力' if row['resist'] else '助力'
            self.tree.insert('', 'end',
                             values=(row['name'], '%.1f' % row['value'], nat),
                             tags=(tag,))
        self.tree.insert('', 'end',
                         values=('阻力合计 / 助力合计',
                                 '%.1f / %.1f' % (r['resist_sum'], r['assist_sum']), ''))
        self.tree.insert('', 'end',
                         values=('合成推力 F', '%.1f' % r['F'], 'N'))
        self.tree.insert('', 'end',
                         values=('驱动扭矩 / 制动扭矩',
                                 '%.3f / %.3f' % (r['T_drive'], r['T_brake']), 'N·m'))

        # 建议
        s = []
        s.append('【丝杠自锁】%s：%s' % (r['lock'], r['lock_detail']))
        if r['mode'] == 'drive':
            s.append('【工况】净阻力 %.1f N，电机需正功驱动；额定扭矩 ≥ %.3f N·m。'
                     % (r['F'], r['T_safe']))
        elif r['mode'] == 'brake':
            s.append('【工况】净自走力 %.1f N（丝杠不自锁，负载会反驱）；'
                     '电机需提供制动扭矩 %.3f N·m 限制下降。' % (r['F_fall'], r['T_brake']))
            s.append('【抱闸】断电后负载会加速下滑，必须配抱闸电机或外置制动器。')
        else:
            s.append('【工况】净自走力 %.1f N，但丝杠自锁，轴向力反驱不动，负载不会自走。'
                     % r['F_fall'])
            s.append('【下降】若需电机主动驱动下降，扭矩 %.3f N·m；'
                     '若靠松开制动器自由下降，须校核自锁可靠性。' % r['T_drive'])
        if r['mode'] != 'brake' or not r['self_locking']:
            if r['lock'] != '可自锁':
                s.append('【抱闸建议】断电保持力矩 ≥ %.3f N·m（静载 1.5 倍保守估算），'
                         '垂直轴务必配抱闸电机或外置制动器。' % r['T_hold'])
        s.append('【波纹管】有效面积 A = %.1f mm²，压差力 %.1f N，弹性力 %.1f N。'
                 % (r['A_bellows'] * 1e6, r['F_press'], r['F_elast']))
        self._set_text('\n'.join(s))
        return r

    def _set_text(self, text):
        self.txt.configure(state='normal')
        self.txt.delete('1.0', 'end')
        self.txt.insert('1.0', text)
        self.txt.configure(state='disabled')

    def on_export(self):
        r = self.on_calc(quiet=True)
        if r is None:
            messagebox.showerror('输入错误', '参数不合法，无法导出。')
            return
        p = self._collect()
        lines = []
        lines.append('丝杠驱动扭矩计算书  %s' % __version__)
        lines.append('作者：%s  %s' % (__author__, __contact__))
        lines.append('生成时间：%s' % datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        lines.append('=' * 48)
        lines.append('【输入参数】')
        labels = {
            'm': '负载质量 m (kg)', 'g': '重力加速度 g (m/s²)', 'a': '加速度 a (m/s²)',
            'v': '目标速度 v (mm/s)', 'Dm': '波纹管中径 Dm (mm)',
            'dP': '压差 ΔP (kPa)', 'k': '刚度 k (N/mm)', 'x': '压缩量 x (mm)',
            'lead': '导程 P (mm/rev)', 'eta': '效率 η', 'mu': '摩擦系数 μ',
            'N': '法向力 N', 'K': '安全系数 K', 'd2': '丝杠中径 d2 (mm)',
            'case': '计算工况', 'chamber': '腔体位置', 'elastic_dir': '弹性力方向',
            'screw_type': '丝杠类型',
        }
        for key, lab in labels.items():
            lines.append('  %-24s %s' % (lab, p[key]))
        lines.append('')
        lines.append('【轴向力明细】')
        for row in r['rows']:
            lines.append('  %-22s %10.2f N   %s' %
                         (row['name'], row['value'], '阻力' if row['resist'] else '助力'))
        lines.append('  %-22s %10.2f N' % ('阻力合计', r['resist_sum']))
        lines.append('  %-22s %10.2f N' % ('助力合计', r['assist_sum']))
        lines.append('  %-22s %10.2f N' % ('合成推力 F', r['F']))
        lines.append('  %-22s %10.2f N' % ('净自走力', r['F_fall']))
        lines.append('')
        lines.append('【计算结果】')
        mode_name = {'drive': '驱动', 'brake': '制动', 'selflock': '自锁保持'}[r['mode']]
        lines.append('  工作工况            %s' % mode_name)
        lines.append('  驱动扭矩            %.4f N·m' % r['T_drive'])
        lines.append('  制动扭矩            %.4f N·m' % r['T_brake'])
        lines.append('  主扭矩 T            %.4f N·m' % r['T'])
        lines.append('  安全系数后扭矩      %.4f N·m' % r['T_safe'])
        lines.append('  转速 n              %.1f rpm' % r['n'])
        lines.append('  功率 P              %.2f W  (%.4f kW)' % (r['P_watt'], r['P_kw']))
        lines.append('  逆效率 η\'           %.4f  (>0 可反驱, ≤0 自锁)' % r['eta_rev'])
        lines.append('  自锁判断            %s' % r['lock'])
        lines.append('  抱闸保持力矩 ≥      %.4f N·m' % r['T_hold'])
        lines.append('')
        lines.append('【说明】')
        lines.append('  ' + r['lock_detail'])
        lines.append('  波纹管有效面积 A = %.1f mm²。' % (r['A_bellows'] * 1e6))
        text = '\n'.join(lines)
        path = filedialog.asksaveasfilename(
            title='保存计算书', defaultextension='.txt',
            filetypes=[('文本文件', '*.txt')],
            initialfile='丝杠扭矩计算书_%s.txt' % datetime.now().strftime('%Y%m%d_%H%M'))
        if path:
            with open(path, 'w', encoding='utf-8') as fp:
                fp.write(text)
            messagebox.showinfo('已保存', '计算书已导出：\n%s' % path)

    def on_copy(self):
        r = self.on_calc(quiet=True)
        if r is None:
            return
        mode_name = {'drive': '驱动', 'brake': '制动', 'selflock': '自锁保持'}[r['mode']]
        text = ('丝杠扭矩计算结果\n'
                '合成推力 F = %.1f N（%s）\n'
                '工作工况：%s\n'
                '驱动扭矩 %.3f N·m / 制动扭矩 %.3f N·m\n'
                '主扭矩 T = %.3f N·m（安全系数后 %.3f N·m）\n'
                '转速 n = %.0f rpm，功率 P = %.1f W\n'
                '丝杠类型：%s，自锁：%s，逆效率 η\'=%.3f\n'
                % (r['F'], '阻力主导' if r['F'] >= 0 else '助力主导',
                   mode_name, r['T_drive'], r['T_brake'], r['T'], r['T_safe'],
                   r['n'], r['P_watt'], self.vars['screw_type'].get(),
                   r['lock'], r['eta_rev']))
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        messagebox.showinfo('已复制', '结果已复制到剪贴板。')

    def on_reset(self):
        for key, val in DEFAULTS.items():
            self.vars[key].set(val)
        self.on_calc(quiet=True)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == '__main__':
    main()
