# -*- coding: utf-8 -*-
from __future__ import division, unicode_literals
from .qt import Q, W
from .geometry import Problem, edge
from .history import clone, same
from .interaction import Preview
from .paving import Rule, default, paths, AUTO, FIXED_RIM


def caption(ui,r):
    items = set(r.rules)
    if len(items)>1:
        return ui.t('mixed_rules')
    rule = r.rules[0]
    if rule is None:
        rule = default(ui.sketch.settings)
    if not rule.fixed:
        return ui.t('size_short').format(rule.amount/getattr(ui.sketch.surface,'unit_scale',1.))
    if rule.mode==FIXED_RIM:
        return ui.t('auto_short').format(int(rule.amount))
    return ui.t('fixed_short').format(int(rule.amount))


def rule_index(rule):
    if not rule.fixed:
        return 2
    return 0 if rule.mode==FIXED_RIM else 1


class RuleDialog(W.QDialog):
    def __init__(self,ui):
        W.QDialog.__init__(self,ui)
        self.ui,self.source,self.candidate = ui,ui.sketch,None
        self.original = clone(self.source)
        group = self.original.chosen()
        self.scale = getattr(self.source.surface,'unit_scale',1.)
        choices = set(rule for r in group for rule in r.rules)
        rule = (group[0].rules[0] if len(choices)==1 else None) or default(self.source.settings)
        t = ui.t
        self.setWindowTitle(t('region_rule'))
        self.setMinimumWidth(350)
        self.setStyleSheet('QDialog {background:#282c32;color:#e1e6ed} QLabel {color:#e1e6ed}')
        layout = W.QVBoxLayout(self)
        ids = ', '.join(r.key for r in group[:8])+(' …' if len(group)>8 else '')
        layout.addWidget(W.QLabel(t('selected_rules').format(ids)))
        form = W.QFormLayout()
        form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        form.setLabelAlignment(Q.AlignLeft)
        layout.addLayout(form)
        def combo(keys,index):
            box = W.QComboBox()
            box.addItems([t(k) for k in keys])
            box.setCurrentIndex(index)
            return box
        actions = ['independent']
        if len(group)>1:
            actions.append('coordinate_rules')
        self.action = combo(actions,0)
        form.addRow(t('scope_rule'),self.action)
        self.method = combo(['auto_rule','fixed','equal'],rule_index(rule))
        self._last_kind = self.method.currentIndex()
        form.addRow(t('rule'),self.method)
        self.count = W.QSpinBox()
        self.count.setRange(1,128)
        self.count.setValue(int(rule.amount) if rule.fixed else ui.count.value())
        self.spacing = W.QDoubleSpinBox()
        self.spacing.setDecimals(4)
        self.spacing.setRange(.0001,1.e8)
        self.spacing.setSingleStep(.1)
        self.spacing.setValue(ui.spacing.value() if rule.fixed else rule.amount/self.scale)
        self.spacing.setToolTip(t('units'))
        self.amount = W.QLabel()
        line = W.QHBoxLayout()
        line.addWidget(self.count)
        line.addWidget(self.spacing)
        form.addRow(self.amount,line)
        self.angle = ui.number(rule.angle,0,180,1,'°')
        form.addRow(t('angle'),self.angle)
        self.mode = combo(['adaptive','fixed_rim','strict'],rule.mode)
        form.addRow(t('seam_mode'),self.mode)
        self.rows = W.QSpinBox()
        self.rows.setRange(0,128)
        self.rows.setSpecialValueText(t('rows_auto'))
        self.rows.setValue(rule.rows)
        form.addRow(t('rows_rule'),self.rows)
        self.hint = W.QLabel()
        self.hint.setTextFormat(Q.PlainText)
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        if any(r.grid and r.grid.version for r in group):
            warning = W.QLabel(t('replace_brush'))
            warning.setWordWrap(True)
            warning.setStyleSheet('color:#ffba63')
            layout.addWidget(warning)
        self.status = W.QLabel()
        self.status.setTextFormat(Q.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(42)
        layout.addWidget(self.status)
        buttons = W.QHBoxLayout()
        layout.addLayout(buttons)
        self.preview = W.QPushButton(t('rule_preview'))
        self.apply = W.QPushButton(t('rule_apply'))
        self.cancel = W.QPushButton(t('cancel'))
        for button in (self.preview,self.apply,self.cancel):
            buttons.addWidget(button)
            button.setAutoDefault(False)
        self.preview.setDefault(True)
        self.preview.clicked.connect(lambda checked=False: self.calculate())
        self.apply.clicked.connect(lambda checked=False: self.commit())
        self.cancel.clicked.connect(self.reject)
        for f in (self.method,self.mode,self.action):
            f.currentIndexChanged.connect(self.changed)
        for f in (self.angle,self.count,self.spacing,self.rows):
            f.setKeyboardTracking(False)
            f.valueChanged.connect(self.changed)
        self.changed()

    def changed(self,*args):
        if self.candidate is not None:
            self.candidate = None
            self.ui.safe(self.ui.paint)
        kind = self.method.currentIndex()
        is_auto = kind==0
        fixed = kind!=2
        if is_auto and self.mode.currentIndex()!=FIXED_RIM:
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(FIXED_RIM)
            self.mode.blockSignals(False)
        elif self._last_kind==0 and not is_auto and self.mode.currentIndex()==FIXED_RIM:
            self.mode.blockSignals(True)
            self.mode.setCurrentIndex(AUTO)
            self.mode.blockSignals(False)
        self._last_kind = kind
        self.amount.setText(self.ui.t('segments' if fixed else 'length'))
        self.count.setVisible(fixed)
        self.spacing.setVisible(not fixed)
        custom = self.action.currentIndex()==0
        for field in (self.method,self.angle,self.count,self.spacing):
            field.setEnabled(custom)
        self.mode.setEnabled(custom and not is_auto)
        self.rows.setEnabled(custom and not is_auto and self.mode.currentIndex()==AUTO)
        if not custom:
            message = self.ui.t('coordinate_hint')
        elif is_auto:
            message = self.ui.t('auto_rule_hint')
        else:
            hint = ('rule_hint','fixed_hint','strict_hint')[self.mode.currentIndex()]
            message = self.ui.t(hint)
        self.hint.setText(message)
        self.status.setText(self.ui.t('preview_hint'))

    def calculate(self):
        ui = self.ui
        try:
            s = clone(self.original)
            kind = self.method.currentIndex()
            is_auto = kind==0
            fixed = kind!=2
            amount = self.count.value() if fixed else self.spacing.value()*self.scale
            mode = FIXED_RIM if is_auto else self.mode.currentIndex()
            rows = self.rows.value() if (not is_auto and self.rows.isEnabled()) else 0
            rule = Rule(amount,fixed,self.angle.value(),mode,rows)
            action = self.action.currentIndex()
            s.set_rules(rule,coordinate=action==1)
            selected = s.chosen()
            def faces(regions):
                return sum(len(r.grid.faces) for r in regions if r.grid)
            rims = {}
            for r in s.regions.values():
                for e,path in paths(r):
                    rims.setdefault(edge(*e),[]).append((r.key,len(path)-1))
            shared = [str(items[0][1]) for e,items in sorted(rims.items())
                      if len(items)==2 and any(k in s.selected for k,n in items)]
            summary = ui.t('rule_result').format(faces(self.original.chosen()),faces(selected),
                         sum(1 for r in selected if r.grid and r.grid.adaptive))
            if shared:
                summary += '\n'+ui.t('rim_result').format(', '.join(shared[:10])+(' …' if len(shared)>10 else ''))
            if ui.editing:
                ui.host.draw(ui.preview_groups(Preview(s),True))
            self.status.setText(summary)
            self.candidate = s
            return True
        except Problem as exc:
            self.status.setText(ui.message(exc.args[0],exc.args[1:]))
        except Exception as exc:
            self.status.setText(ui.t('failed').format(type(exc).__name__))
            ui.log('failed',type(exc).__name__)
        self.candidate = None
        ui.safe(ui.paint)
        return False

    def commit(self):
        if self.candidate is not None or self.calculate():
            self.accept()


def edit(ui):
    dialog = RuleDialog(ui)
    try:
        if not dialog.exec_() or dialog.candidate is None:
            return False
        if (ui.sketch is not dialog.source or not same(ui.sketch,dialog.original)
                or not ui.sketch.surface.valid()):
            raise Problem('conflict')
        ui.sketch.__dict__.update(dialog.candidate.__dict__)
        return True
    finally:
        dialog.deleteLater()
        ui.safe(ui.paint)
