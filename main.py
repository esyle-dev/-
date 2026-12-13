import sys, os, sqlite3, json, shutil, urllib.request, urllib.parse, csv, secrets, time
from pathlib import Path
from datetime import datetime, date
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QAction, QPixmap, QFont, QIcon
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QLineEdit,QDoubleSpinBox,QSpinBox,QTableWidget,QTableWidgetItem,QTabWidget,QMessageBox,QDialog,QFormLayout,QComboBox,QTextEdit,QHeaderView,QFileDialog,QInputDialog,QCheckBox,QGroupBox,QSplitter,QAbstractItemView,QMenu)
from PySide6.QtPrintSupport import QPrinter, QPrintDialog

APP_NAME='Сима'
DATA_DIR=Path(os.environ.get('APPDATA', str(Path.home()))) / 'SimaStore'
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH=DATA_DIR/'sima.sqlite3'
BACKUP_DIR=DATA_DIR/'backups'; BACKUP_DIR.mkdir(exist_ok=True)

LIGHT='''QWidget{background:#f4f6f8;color:#20242a;font-size:13px} QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTextEdit,QTableWidget{background:white;border:1px solid #d9dee5;border-radius:7px;padding:7px;color:#20242a} QPushButton{background:#e8edf3;border:0;border-radius:8px;padding:9px 14px;color:#20242a} QPushButton:hover{background:#dce5ef} QPushButton#primary{background:#276ef1;color:white;font-weight:600} QPushButton#danger{background:#ffe5e5;color:#a21c1c} QTabWidget::pane{border:0} QTabBar::tab{background:#e8edf3;padding:11px 18px;border-radius:7px;margin:3px} QTabBar::tab:selected{background:#276ef1;color:white} QHeaderView::section{background:#e9eef4;padding:8px;border:0;font-weight:600} QGroupBox{border:1px solid #d9dee5;border-radius:10px;margin-top:12px;padding:12px;font-weight:600}'''
DARK='''QWidget{background:#171a20;color:#e8ebf0;font-size:13px} QLineEdit,QSpinBox,QDoubleSpinBox,QComboBox,QTextEdit,QTableWidget{background:#222731;border:1px solid #353d49;border-radius:7px;padding:7px;color:#e8ebf0} QPushButton{background:#2b323e;border:0;border-radius:8px;padding:9px 14px;color:#e8ebf0} QPushButton:hover{background:#394454} QPushButton#primary{background:#3478f6;color:white;font-weight:600} QPushButton#danger{background:#512b31;color:#ffb7bd} QTabWidget::pane{border:0} QTabBar::tab{background:#252c36;padding:11px 18px;border-radius:7px;margin:3px} QTabBar::tab:selected{background:#3478f6;color:white} QHeaderView::section{background:#252c36;padding:8px;border:0;font-weight:600} QGroupBox{border:1px solid #353d49;border-radius:10px;margin-top:12px;padding:12px;font-weight:600}'''

def money(v): return f'{float(v):,.2f}'.replace(',', ' ').replace('.', ',')+' ₽'
def now(): return datetime.now().isoformat(timespec='seconds')

class DB:
 def __init__(self):
  self.c=sqlite3.connect(DB_PATH); self.c.row_factory=sqlite3.Row; self.c.execute('PRAGMA foreign_keys=ON'); self.c.execute('PRAGMA journal_mode=WAL'); self.c.execute('PRAGMA synchronous=FULL'); self.init()
 def init(self):
  self.c.executescript('''
  CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, barcode TEXT UNIQUE, name TEXT NOT NULL, category TEXT DEFAULT 'Без категории', price REAL NOT NULL DEFAULT 0, image TEXT, created TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY, created TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Черновик', total REAL NOT NULL DEFAULT 0, note TEXT DEFAULT '');
  CREATE TABLE IF NOT EXISTS receipt_items(id INTEGER PRIMARY KEY, receipt_id INTEGER NOT NULL REFERENCES receipts(id) ON DELETE CASCADE, product_id INTEGER NOT NULL REFERENCES products(id), qty INTEGER NOT NULL CHECK(qty>0), unit_price REAL NOT NULL CHECK(unit_price>=0), UNIQUE(receipt_id,product_id));
  CREATE TABLE IF NOT EXISTS stock_batches(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), receipt_id INTEGER REFERENCES receipts(id), qty_in INTEGER NOT NULL, qty_left INTEGER NOT NULL CHECK(qty_left>=0), unit_cost REAL NOT NULL DEFAULT 0, created TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS sales(id INTEGER PRIMARY KEY, created TEXT NOT NULL, total REAL NOT NULL);
  CREATE TABLE IF NOT EXISTS sale_items(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id), product_id INTEGER NOT NULL REFERENCES products(id), qty INTEGER NOT NULL, unit_price REAL NOT NULL);
  CREATE TABLE IF NOT EXISTS extras(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, price REAL NOT NULL DEFAULT 0);
  CREATE TABLE IF NOT EXISTS sale_extra_items(id INTEGER PRIMARY KEY, sale_id INTEGER NOT NULL REFERENCES sales(id), extra_id INTEGER NOT NULL REFERENCES extras(id), name TEXT NOT NULL, qty INTEGER NOT NULL, unit_price REAL NOT NULL);
  CREATE TABLE IF NOT EXISTS labels(id INTEGER PRIMARY KEY, product_id INTEGER NOT NULL REFERENCES products(id), name TEXT NOT NULL, price REAL NOT NULL, barcode TEXT, created TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
  '''); self.c.commit()
 def query(self,s,p=()): return self.c.execute(s,p).fetchall()
 def one(self,s,p=()): return self.c.execute(s,p).fetchone()
 def run(self,s,p=()):
  with self.c: return self.c.execute(s,p)
 def backup(self):
  dst=BACKUP_DIR/f'sima_{datetime.now():%Y%m%d_%H%M%S}.sqlite3'; target=sqlite3.connect(dst)
  self.c.backup(target); target.close()
  files=sorted(BACKUP_DIR.glob('*.sqlite3'), key=lambda p:p.stat().st_mtime, reverse=True)
  for f in files[30:]: f.unlink(missing_ok=True)
  return dst

DBX=DB()

class ProductDialog(QDialog):
 def __init__(self,parent=None,product=None,barcode=''):
  super().__init__(parent); self.setWindowTitle('Товар'); self.setMinimumWidth(420); self.product=product
  f=QFormLayout(self); self.bar=QLineEdit(barcode or (product['barcode'] or '' if product else '')); self.name=QLineEdit(product['name'] if product else ''); self.cat=QLineEdit(product['category'] if product else ''); self.price=QDoubleSpinBox(); self.price.setMaximum(999999999); self.price.setDecimals(2); self.price.setSuffix(' ₽'); self.price.setValue(float(product['price']) if product else 0); self.image=QLineEdit(product['image'] or '' if product else '')
  lookup=QPushButton('Найти данные по штрихкоду'); lookup.clicked.connect(self.lookup)
  gen=QPushButton('Сгенерировать EAN-13'); gen.clicked.connect(self.generate_barcode)
  f.addRow('Штрихкод',self.bar); f.addRow('',lookup); f.addRow('',gen); f.addRow('Название',self.name); f.addRow('Категория',self.cat); f.addRow('Цена за единицу',self.price); f.addRow('Путь к фото',self.image)
  browse=QPushButton('Выбрать фото…'); browse.clicked.connect(self.browse); f.addRow('',browse)
  buttons=QHBoxLayout(); ok=QPushButton('Сохранить'); ok.setObjectName('primary'); ok.clicked.connect(self.accept); cancel=QPushButton('Отмена'); cancel.clicked.connect(self.reject); buttons.addWidget(ok); buttons.addWidget(cancel); f.addRow(buttons)
 def generate_barcode(self):
  digits='200'+''.join(str(secrets.randbelow(10)) for _ in range(9))
  checksum=(10-(sum(int(d)*(1 if i%2==0 else 3) for i,d in enumerate(digits))%10))%10
  self.bar.setText(digits+str(checksum))
 def browse(self):
  p,_=QFileDialog.getOpenFileName(self,'Фото товара','','Изображения (*.png *.jpg *.jpeg *.webp)')
  if p:self.image.setText(p)
 def lookup(self):
  code=self.bar.text().strip()
  if not code: QMessageBox.information(self,'Штрихкод','Сначала введите или отсканируйте штрихкод.'); return
  url='https://world.openfoodfacts.org/api/v2/product/'+urllib.parse.quote(code)+'.json?fields=product_name,product_name_ru,abbreviated_product_name,categories,categories_tags,image_front_url,image_url'
  req=urllib.request.Request(url,headers={
   'User-Agent':'SimaStore/1.2 (Windows desktop inventory application)',
   'Accept':'application/json'
  })
  last_error=None; data=None
  # TLS handshake может зависать на отдельных сетях. Делаем две попытки
  # с увеличенным тайм-аутом; проверку сертификата SSL не отключаем.
  for attempt in range(2):
   try:
    with urllib.request.urlopen(req,timeout=60) as r:
     data=json.loads(r.read().decode('utf-8'))
    last_error=None
    break
   except Exception as e:
    last_error=e
    if attempt == 0: time.sleep(1.5)
  if last_error is not None:
   QMessageBox.warning(self,'Поиск','Не удалось подключиться к Open Food Facts после двух попыток.\n\nПроверьте доступ к world.openfoodfacts.org через HTTPS (порт 443), дату/время Windows и настройки прокси/антивируса. Данные можно заполнить вручную.\n\nПодробности: '+str(last_error))
   return
  p=data.get('product') or {}
  name=p.get('product_name_ru') or p.get('product_name') or p.get('abbreviated_product_name')
  if name:self.name.setText(name)
  cats=p.get('categories') or p.get('categories_tags') or []
  if isinstance(cats,str): cats=[x.strip() for x in cats.split(',')]
  if cats:self.cat.setText(str(cats[0]).replace('en:','').replace('ru:','').replace('-',' ').title())
  img=p.get('image_front_url') or p.get('image_url')
  if img:self.image.setText(img)
  if not name: QMessageBox.information(self,'Поиск','В Open Food Facts товар не найден. Заполните данные вручную.')
 def values(self): return self.bar.text().strip(),self.name.text().strip(),self.cat.text().strip() or 'Без категории',self.price.value(),self.image.text().strip()

class ReceiveDialog(QDialog):
 def __init__(self,parent):
  super().__init__(parent); self.setWindowTitle('Добавить поступление'); self.setMinimumWidth(420); self.parent=parent; f=QFormLayout(self)
  self.bar=QLineEdit(); self.bar.setPlaceholderText('Отсканируйте штрихкод и нажмите Enter'); self.name=QLineEdit(); self.cat=QLineEdit('Без категории'); self.price=QDoubleSpinBox(); self.price.setMaximum(99999999); self.price.setDecimals(2); self.price.setSuffix(' ₽'); self.qty=QSpinBox(); self.qty.setRange(1,1000000); self.qty.setValue(1)
  self.bar.returnPressed.connect(self.scan); f.addRow('Штрихкод',self.bar); f.addRow('Название',self.name); f.addRow('Категория',self.cat); f.addRow('Цена продажи',self.price); f.addRow('Количество',self.qty)
  b=QPushButton('Найти товар по коду'); b.clicked.connect(self.scan); f.addRow('',b); row=QHBoxLayout(); save=QPushButton('Добавить в накладную'); save.setObjectName('primary'); save.clicked.connect(self.accept); cancel=QPushButton('Отмена'); cancel.clicked.connect(self.reject); row.addWidget(save); row.addWidget(cancel); f.addRow(row)
 def scan(self):
  code=self.bar.text().strip()
  if not code:return
  p=DBX.one('SELECT * FROM products WHERE barcode=?',(code,))
  if p:self.name.setText(p['name']); self.cat.setText(p['category']); self.price.setValue(p['price'])
  else:
   d=ProductDialog(self,barcode=code)
   if d.exec():
    bc,n,c,pr,img=d.values()
    if n:self.name.setText(n); self.cat.setText(c); self.price.setValue(pr)
    self.bar.setText(bc)
 def values(self):return self.bar.text().strip(),self.name.text().strip(),self.cat.text().strip() or 'Без категории',self.price.value(),self.qty.value()

class Sima(QMainWindow):
 def __init__(self):
  super().__init__(); self.setWindowTitle('Сима — учёт магазина'); self.resize(1380,850); self.cart={}; self.cart_extra={}; self.current_receipt=None; self.dark=DBX.one("SELECT value FROM settings WHERE key='dark'"); self.dark=bool(int(self.dark['value'])) if self.dark else False
  root=QWidget(); self.setCentralWidget(root); v=QVBoxLayout(root); header=QHBoxLayout(); title=QLabel('Сима'); title.setStyleSheet('font-size:26px;font-weight:700'); subtitle=QLabel('Управление магазином'); subtitle.setStyleSheet('color:#87909d'); header.addWidget(title); header.addWidget(subtitle); header.addStretch(); self.status=QLabel('Локальная база данных'); header.addWidget(self.status); v.addLayout(header)
  self.tabs=QTabWidget(); v.addWidget(self.tabs)
  self.products_tab=QWidget(); self.tabs.addTab(self.products_tab,'Товары / Продажи'); self.build_products()
  self.docs_tab=QWidget(); self.tabs.addTab(self.docs_tab,'Документы'); self.build_docs()
  self.exp_tab=QWidget(); self.tabs.addTab(self.exp_tab,'Расход'); self.build_expenses()
  self.extra_tab=QWidget(); self.tabs.addTab(self.extra_tab,'Доп. товары'); self.build_extras()
  self.labels_tab=QWidget(); self.tabs.addTab(self.labels_tab,'Ценники'); self.build_labels()
  self.analytics_tab=QWidget(); self.tabs.addTab(self.analytics_tab,'Аналитика'); self.build_analytics()
  self.settings_tab=QWidget(); self.tabs.addTab(self.settings_tab,'Настройки'); self.build_settings()
  self.refresh_all(); self.apply_theme(); self.timer=QTimer(self); self.timer.timeout.connect(self.autobackup); self.timer.start(15*60*1000)
 def autobackup(self):
  try: DBX.backup(); self.status.setText('Резервная копия создана')
  except Exception as e:self.status.setText('Ошибка резервирования: '+str(e))
 def build_products(self):
  l=QHBoxLayout(self.products_tab); left=QVBoxLayout(); right=QVBoxLayout(); l.addLayout(left,3); l.addLayout(right,2)
  top=QHBoxLayout(); self.search=QLineEdit(); self.search.setPlaceholderText('Поиск по названию или штрихкоду…'); self.search.textChanged.connect(self.refresh_products); add=QPushButton('+ Добавить товар'); add.setObjectName('primary'); add.clicked.connect(self.add_product); receive=QPushButton('Приёмка / накладная'); receive.clicked.connect(self.receive); top.addWidget(self.search); top.addWidget(add); top.addWidget(receive); left.addLayout(top)
  self.ptable=QTableWidget(0,5); self.ptable.setHorizontalHeaderLabels(['Штрихкод','Товар','Категория','Цена','Остаток']); self.ptable.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch); self.ptable.setSelectionBehavior(QAbstractItemView.SelectRows); self.ptable.setEditTriggers(QAbstractItemView.NoEditTriggers); self.ptable.cellDoubleClicked.connect(self.edit_selected); self.ptable.cellClicked.connect(self.show_product_actions); left.addWidget(self.ptable)
  actions=QHBoxLayout(); edit=QPushButton('Изменить'); edit.clicked.connect(self.edit_selected); label=QPushButton('Ценник'); label.clicked.connect(self.print_selected_label); delete=QPushButton('Удалить'); delete.setObjectName('danger'); delete.clicked.connect(self.delete_product); plus=QPushButton('В чек  +'); plus.setObjectName('primary'); plus.clicked.connect(self.add_selected_to_cart); actions.addWidget(edit); actions.addWidget(label); actions.addWidget(delete); actions.addWidget(plus); left.addLayout(actions)
  right.addWidget(QLabel('Текущий чек')); self.cart_table=QTableWidget(0,4); self.cart_table.setHorizontalHeaderLabels(['Товар','Кол-во','Цена','Сумма']); self.cart_table.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch); right.addWidget(self.cart_table)
  row=QHBoxLayout(); self.total=QLabel('Итого: 0,00 ₽'); self.total.setStyleSheet('font-size:18px;font-weight:700'); clear=QPushButton('Очистить'); clear.clicked.connect(self.clear_cart); row.addWidget(self.total); row.addStretch(); row.addWidget(clear); right.addLayout(row)
  pay=QPushButton('К оплате'); pay.setObjectName('primary'); pay.clicked.connect(self.checkout); right.addWidget(pay)
  self.cart_hint=QLabel('Нажмите на товар, чтобы открыть действия, или отсканируйте штрихкод. Количество в чеке можно менять прямо в таблице.'); self.cart_hint.setWordWrap(True); right.addWidget(self.cart_hint)
  self.search.returnPressed.connect(self.scan_to_cart)
 def build_docs(self):
  l=QVBoxLayout(self.docs_tab); row=QHBoxLayout(); b=QPushButton('Новая накладная'); b.setObjectName('primary'); b.clicked.connect(self.receive); export=QPushButton('Экспорт выбранной'); export.clicked.connect(self.export_receipt); row.addWidget(b); row.addWidget(export); row.addStretch(); l.addLayout(row); self.dtable=QTableWidget(0,5); self.dtable.setHorizontalHeaderLabels(['№','Дата','Статус','Позиций','Сумма']); self.dtable.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch); self.dtable.setSelectionBehavior(QAbstractItemView.SelectRows); l.addWidget(self.dtable); self.dtable.cellDoubleClicked.connect(self.preview_receipt)
 def build_expenses(self):
  l=QVBoxLayout(self.exp_tab); self.stable=QTableWidget(0,5); self.stable.setHorizontalHeaderLabels(['Дата продажи','Товар','Категория','Кол-во','Цена']); self.stable.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch); l.addWidget(self.stable)
 def build_extras(self):
  l=QVBoxLayout(self.extra_tab); f=QHBoxLayout(); self.exname=QLineEdit(); self.exname.setPlaceholderText('Название, например пакет'); self.exprice=QDoubleSpinBox(); self.exprice.setMaximum(999999); self.exprice.setDecimals(2); self.exprice.setSuffix(' ₽'); add=QPushButton('Добавить'); add.setObjectName('primary'); add.clicked.connect(self.add_extra); f.addWidget(self.exname); f.addWidget(self.exprice); f.addWidget(add); l.addLayout(f); self.extable=QTableWidget(0,3); self.extable.setHorizontalHeaderLabels(['Название','Цена','Действие']); self.extable.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch); l.addWidget(self.extable)
 def build_labels(self):
  l=QVBoxLayout(self.labels_tab); l.addWidget(QLabel('Сохранённые макеты ценников. Для печати выберите товар во вкладке «Товары» и нажмите «Ценник».')); self.ltable=QTableWidget(0,4); self.ltable.setHorizontalHeaderLabels(['Товар','Название на ценнике','Цена','Штрихкод']); self.ltable.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch); l.addWidget(self.ltable); b=QPushButton('Печать выбранного ценника'); b.clicked.connect(self.print_saved_label); l.addWidget(b)
 def build_analytics(self):
  l=QVBoxLayout(self.analytics_tab); row=QHBoxLayout(); self.period=QComboBox(); self.period.addItems(['Неделя','Месяц','Квартал','Год']); go=QPushButton('Обновить'); go.clicked.connect(self.refresh_analytics); row.addWidget(QLabel('Период')); row.addWidget(self.period); row.addWidget(go); row.addStretch(); l.addLayout(row); self.analtext=QTextEdit(); self.analtext.setReadOnly(True); l.addWidget(self.analtext)
 def build_settings(self):
  l=QVBoxLayout(self.settings_tab); self.darkcheck=QCheckBox('Тёмная тема'); self.darkcheck.setChecked(self.dark); self.darkcheck.stateChanged.connect(self.toggle_theme); l.addWidget(self.darkcheck); backup=QPushButton('Создать резервную копию сейчас'); backup.clicked.connect(self.manual_backup); restore=QPushButton('Открыть папку с данными'); restore.clicked.connect(lambda:os.startfile(str(DATA_DIR)) if os.name=='nt' else QMessageBox.information(self,'Папка данных',str(DATA_DIR))); l.addWidget(backup); l.addWidget(restore); l.addWidget(QLabel(f'База данных: {DB_PATH}\nАвтоматическое резервирование: каждые 15 минут (хранится до 30 копий).'))
 def apply_theme(self): QApplication.instance().setStyleSheet(DARK if self.dark else LIGHT)
 def toggle_theme(self,state): self.dark=bool(state); DBX.run('INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)',('dark','1' if self.dark else '0')); self.apply_theme()
 def manual_backup(self):
  p=DBX.backup(); QMessageBox.information(self,'Резервная копия',f'Копия сохранена:\n{p}')
 def stock(self,pid): return int(DBX.one('SELECT COALESCE(SUM(qty_left),0) n FROM stock_batches WHERE product_id=?',(pid,))['n'])
 def refresh_all(self): self.refresh_products(); self.refresh_docs(); self.refresh_expenses(); self.refresh_extras(); self.refresh_labels(); self.refresh_analytics()
 def refresh_products(self):
  if not hasattr(self,'ptable'):return
  q=self.search.text().strip() if hasattr(self,'search') else ''; rows=DBX.query('SELECT * FROM products WHERE name LIKE ? OR barcode LIKE ? ORDER BY name',(f'%{q}%',f'%{q}%')); self.ptable.setRowCount(len(rows))
  for i,p in enumerate(rows):
   vals=[p['barcode'] or '',p['name'],p['category'],money(p['price']),str(self.stock(p['id']))]
   for j,x in enumerate(vals): it=QTableWidgetItem(x); it.setData(Qt.UserRole,p['id']); self.ptable.setItem(i,j,it)
 def selected_pid(self,table):
  r=table.currentRow(); return table.item(r,0).data(Qt.UserRole) if r>=0 and table.item(r,0) else None
 def add_product(self):
  d=ProductDialog(self)
  if d.exec():self.save_product(d.values())
 def save_product(self,vals):
  bc,n,c,pr,img=vals
  if not n:QMessageBox.warning(self,'Проверка','Название товара обязательно.');return
  try:DBX.run('INSERT INTO products(barcode,name,category,price,image,created) VALUES(?,?,?,?,?,?)',(bc or None,n,c,pr,img,now()))
  except sqlite3.IntegrityError:QMessageBox.warning(self,'Штрихкод','Такой штрихкод уже есть в каталоге.');return
  self.refresh_products()
 def edit_selected(self):
  pid=self.selected_pid(self.ptable)
  if not pid:return
  p=DBX.one('SELECT * FROM products WHERE id=?',(pid,)); d=ProductDialog(self,p)
  if d.exec():
   bc,n,c,pr,img=d.values()
   try:DBX.run('UPDATE products SET barcode=?,name=?,category=?,price=?,image=? WHERE id=?',(bc or None,n,c,pr,img,pid))
   except sqlite3.IntegrityError:QMessageBox.warning(self,'Штрихкод','Этот штрихкод уже назначен другому товару.');return
   self.refresh_products()
 def delete_product(self):
  pid=self.selected_pid(self.ptable)
  if not pid:return
  if QMessageBox.question(self,'Удаление','Удалить товар? История продаж и поступлений может запрещать удаление.')!=QMessageBox.Yes:return
  try:DBX.run('DELETE FROM products WHERE id=?',(pid,));self.refresh_all()
  except sqlite3.IntegrityError:QMessageBox.warning(self,'Нельзя удалить','У товара есть история поступлений или продаж. Вместо удаления измените его название или цену.')
 def show_product_actions(self,row,column):
  # По исходному сценарию нажатие на позицию открывает меню действий.
  self.ptable.selectRow(row)
  menu=QMenu(self)
  edit=menu.addAction('Изменить товар')
  label=menu.addAction('Печать ценника')
  add=menu.addAction('Добавить в чек')
  menu.addSeparator()
  delete=menu.addAction('Удалить товар')
  chosen=menu.exec(self.ptable.mapToGlobal(self.ptable.visualItemRect(self.ptable.item(row,column)).center()))
  if chosen==edit:self.edit_selected()
  elif chosen==label:self.print_selected_label()
  elif chosen==add:self.add_selected_to_cart()
  elif chosen==delete:self.delete_product()
 def print_selected_label(self):
  pid=self.selected_pid(self.ptable)
  if not pid:return
  p=DBX.one('SELECT * FROM products WHERE id=?',(pid,))
  if p:self.print_label(p['name'],p['price'],p['barcode'],pid,True)
 def add_selected_to_cart(self):
  pid=self.selected_pid(self.ptable)
  if pid:self.cart[pid]=self.cart.get(pid,0)+1;self.refresh_cart()
 def scan_to_cart(self):
  code=self.search.text().strip(); p=DBX.one('SELECT * FROM products WHERE barcode=?',(code,))
  if p:self.cart[p['id']]=self.cart.get(p['id'],0)+1;self.refresh_cart();self.search.clear()
  elif code:QMessageBox.information(self,'Не найдено','Товар с таким штрихкодом не найден. Добавьте его через «Добавить товар» или приёмку.')
 def set_cart_quantity(self,kind,item_id,qty):
  target=self.cart if kind=='product' else self.cart_extra
  if item_id in target:
   target[item_id]=max(1,int(qty))
   self.refresh_cart()
 def refresh_cart(self):
  rows=[]; total=0
  for pid,qty in self.cart.items():
   p=DBX.one('SELECT * FROM products WHERE id=?',(pid,))
   if p: rows.append(('product',pid,p['name'],qty,p['price'],qty*p['price']));total+=qty*p['price']
  for eid,qty in self.cart_extra.items():
   p=DBX.one('SELECT * FROM extras WHERE id=?',(eid,))
   if p:rows.append(('extra',eid,p['name'],qty,p['price'],qty*p['price']));total+=qty*p['price']
  self.cart_table.setRowCount(len(rows))
  for i,row in enumerate(rows):
   kind,item_id,name,qty,unit_price,line_total=row
   self.cart_table.setItem(i,0,QTableWidgetItem(name))
   spin=QSpinBox();spin.setRange(1,1000000);spin.setValue(int(qty));spin.setFixedWidth(88)
   spin.valueChanged.connect(lambda value,k=kind,item=item_id:self.set_cart_quantity(k,item,value))
   self.cart_table.setCellWidget(i,1,spin)
   self.cart_table.setItem(i,2,QTableWidgetItem(money(unit_price)))
   self.cart_table.setItem(i,3,QTableWidgetItem(money(line_total)))
  self.total.setText('Итого: '+money(total))
 def clear_cart(self):self.cart={};self.cart_extra={};self.refresh_cart()
 def checkout(self):
  if not self.cart and not self.cart_extra:return
  extras=DBX.query('SELECT * FROM extras ORDER BY name')
  if extras:
   dlg=QDialog(self);dlg.setWindowTitle('Что-то ещё?');v=QVBoxLayout(dlg);v.addWidget(QLabel('Добавить дополнительные товары в чек?'))
   for e in extras:
    row=QHBoxLayout();cb=QCheckBox(f"{e['name']} — {money(e['price'])}");sp=QSpinBox();sp.setRange(1,999);sp.setValue(1);sp.setEnabled(False);cb.toggled.connect(sp.setEnabled);row.addWidget(cb);row.addWidget(sp);v.addLayout(row);cb.setProperty('eid',e['id']);sp.setProperty('eid',e['id']);
    def addextra(checked, eid=e['id'], spin=sp):
     if checked:self.cart_extra[eid]=spin.value()
     else:self.cart_extra.pop(eid,None)
    cb.toggled.connect(addextra);sp.valueChanged.connect(lambda val,eid=e['id']:self.cart_extra.__setitem__(eid,val) if eid in self.cart_extra else None)
   b=QPushButton('Продолжить к оплате');b.setObjectName('primary');b.clicked.connect(dlg.accept);v.addWidget(b)
   if dlg.exec()!=QDialog.Accepted:return
  try:
   with DBX.c:
    total=0
    for pid,qty in self.cart.items():
     p=DBX.one('SELECT * FROM products WHERE id=?',(pid,)); total+=p['price']*qty
     available=self.stock(pid)
     if qty>available:raise ValueError(f"Недостаточно товара «{p['name']}»: в наличии {available}, в чеке {qty}.")
    for eid,qty in self.cart_extra.items():e=DBX.one('SELECT * FROM extras WHERE id=?',(eid,));total+=e['price']*qty
    cur=DBX.c.execute('INSERT INTO sales(created,total) VALUES(?,?)',(now(),total));sid=cur.lastrowid
    for pid,qty in self.cart.items():
     p=DBX.one('SELECT * FROM products WHERE id=?',(pid,));DBX.c.execute('INSERT INTO sale_items(sale_id,product_id,qty,unit_price) VALUES(?,?,?,?)',(sid,pid,qty,p['price']))
     batches=DBX.c.execute('SELECT id,qty_left FROM stock_batches WHERE product_id=? AND qty_left>0 ORDER BY id',(pid,)).fetchall();left=qty
     for b in batches:
      take=min(left,b['qty_left']);DBX.c.execute('UPDATE stock_batches SET qty_left=qty_left-? WHERE id=?',(take,b['id']));left-=take
      if left==0:break
    for eid,qty in self.cart_extra.items():
     e=DBX.one('SELECT * FROM extras WHERE id=?',(eid,));DBX.c.execute('INSERT INTO sale_extra_items(sale_id,extra_id,name,qty,unit_price) VALUES(?,?,?,?,?)',(sid,eid,e['name'],qty,e['price']))
   self.clear_cart();self.refresh_all();QMessageBox.information(self,'Продажа сохранена',f'Продажа №{sid}\nИтого: {money(total)}')
  except ValueError as e:QMessageBox.warning(self,'Недостаточно остатка',str(e))
 def receive(self):
  if self.current_receipt is None:
   choice=QMessageBox.question(self,'Новая накладная','Создать новую накладную для поступления?',QMessageBox.Yes|QMessageBox.No|QMessageBox.Cancel)
   if choice==QMessageBox.Cancel:return
   if choice==QMessageBox.No:return
   cur=DBX.run('INSERT INTO receipts(created,status,total) VALUES(?,?,0)',(now(),'Черновик'));self.current_receipt=cur.lastrowid
  d=ReceiveDialog(self)
  if d.exec():
   bc,n,c,pr,qty=d.values()
   if not n:QMessageBox.warning(self,'Проверка','Укажите название товара.');return
   p=DBX.one('SELECT * FROM products WHERE barcode=?',(bc,)) if bc else None
   if p:pid=p['id'];DBX.run('UPDATE products SET name=?,category=?,price=? WHERE id=?',(n,c,pr,pid))
   else:
    try:cur=DBX.run('INSERT INTO products(barcode,name,category,price,created) VALUES(?,?,?,?,?)',(bc or None,n,c,pr,now()));pid=cur.lastrowid
    except sqlite3.IntegrityError:QMessageBox.warning(self,'Ошибка','Штрихкод уже используется.');return
   try:
    with DBX.c:
     existing=DBX.one('SELECT id,qty FROM receipt_items WHERE receipt_id=? AND product_id=?',(self.current_receipt,pid))
     if existing:DBX.c.execute('UPDATE receipt_items SET qty=qty+?,unit_price=? WHERE id=?',(qty,pr,existing['id']))
     else:DBX.c.execute('INSERT INTO receipt_items(receipt_id,product_id,qty,unit_price) VALUES(?,?,?,?)',(self.current_receipt,pid,qty,pr))
     DBX.c.execute('INSERT INTO stock_batches(product_id,receipt_id,qty_in,qty_left,unit_cost,created) VALUES(?,?,?,?,?,?)',(pid,self.current_receipt,qty,qty,pr,now()))
     total=DBX.c.execute('SELECT SUM(qty*unit_price) FROM receipt_items WHERE receipt_id=?',(self.current_receipt,)).fetchone()[0] or 0
     DBX.c.execute('UPDATE receipts SET total=? WHERE id=?',(total,self.current_receipt))
    self.autobackup();self.refresh_all()
    again=QMessageBox.question(self,'Позиция добавлена','Добавить ещё один товар в эту накладную?',QMessageBox.Yes|QMessageBox.No)
    if again==QMessageBox.Yes:self.receive()
    else:
     if QMessageBox.question(self,'Завершить накладную','Сохранить и завершить накладную?')==QMessageBox.Yes:
      DBX.run("UPDATE receipts SET status='Сохранена' WHERE id=?",(self.current_receipt,));self.current_receipt=None;self.refresh_all()
   except Exception as e:QMessageBox.critical(self,'Ошибка сохранения',str(e))
 def refresh_docs(self):
  if not hasattr(self,'dtable'):return
  rows=DBX.query('SELECT r.*,COUNT(ri.id) n FROM receipts r LEFT JOIN receipt_items ri ON ri.receipt_id=r.id GROUP BY r.id ORDER BY r.created DESC');self.dtable.setRowCount(len(rows))
  for i,r in enumerate(rows):
   for j,x in enumerate([str(r['id']),r['created'].replace('T',' '),r['status'],str(r['n']),money(r['total'])]):self.dtable.setItem(i,j,QTableWidgetItem(x))
 def selected_receipt(self):r=self.dtable.currentRow();return int(self.dtable.item(r,0).text()) if r>=0 else None
 def preview_receipt(self,row,col):
  rid=self.selected_receipt()
  if not rid:return
  r=DBX.one('SELECT * FROM receipts WHERE id=?',(rid,));items=DBX.query('SELECT p.name,p.barcode,ri.qty,ri.unit_price FROM receipt_items ri JOIN products p ON p.id=ri.product_id WHERE ri.receipt_id=?',(rid,))
  dlg=QDialog(self);dlg.setWindowTitle(f'Накладная №{rid}');dlg.resize(650,500);v=QVBoxLayout(dlg);t=QTableWidget(len(items),4);t.setHorizontalHeaderLabels(['Товар','Штрихкод','Количество','Цена']);t.horizontalHeader().setSectionResizeMode(0,QHeaderView.Stretch)
  for i,x in enumerate(items):
   for j,val in enumerate([x['name'],x['barcode'] or '',str(x['qty']),money(x['unit_price'])]):t.setItem(i,j,QTableWidgetItem(val))
  v.addWidget(QLabel(f"Накладная №{rid} · {r['created']} · {r['status']}"));v.addWidget(t);v.addWidget(QLabel('Итого: '+money(r['total'])));b=QPushButton('Экспорт DOCX / Excel');b.clicked.connect(self.export_receipt);v.addWidget(b);dlg.exec()
 def export_receipt(self):
  rid=self.selected_receipt()
  if not rid:QMessageBox.information(self,'Экспорт','Выберите накладную.');return
  r=DBX.one('SELECT * FROM receipts WHERE id=?',(rid,));items=DBX.query('SELECT p.name,p.barcode,p.category,ri.qty,ri.unit_price FROM receipt_items ri JOIN products p ON p.id=ri.product_id WHERE ri.receipt_id=?',(rid,))
  path,_=QFileDialog.getSaveFileName(self,'Сохранить накладную',f'Накладная_{rid}.xlsx','Excel (*.xlsx);;Word (*.docx);;CSV (*.csv)')
  if not path:return
  try:
   if path.endswith('.xlsx'):
    from openpyxl import Workbook
    w=Workbook();s=w.active;s.title='Накладная';s.append([f"Накладная №{rid}",r['created']]);s.append(['Товар','Штрихкод','Категория','Количество','Цена','Сумма'])
    for x in items:s.append([x['name'],x['barcode'],x['category'],x['qty'],x['unit_price'],x['qty']*x['unit_price']])
    s.append(['','','','','Итого',r['total']]);w.save(path)
   elif path.endswith('.docx'):
    from docx import Document
    d=Document();d.add_heading(f'Накладная №{rid}',0);d.add_paragraph(r['created']);t=d.add_table(rows=1,cols=5);t.style='Table Grid'
    for c,x in zip(t.rows[0].cells,['Товар','Штрихкод','Категория','Кол-во','Цена']):c.text=x
    for x in items:
     cells=t.add_row().cells
     for c,val in zip(cells,[x['name'],x['barcode'] or '',x['category'],str(x['qty']),money(x['unit_price'])]):c.text=val
    d.add_paragraph('Итого: '+money(r['total']));d.save(path)
   else:
    with open(path,'w',newline='',encoding='utf-8-sig') as f:
     wr=csv.writer(f,delimiter=';');wr.writerow(['Товар','Штрихкод','Категория','Количество','Цена']);[wr.writerow([x['name'],x['barcode'],x['category'],x['qty'],x['unit_price']]) for x in items]
   QMessageBox.information(self,'Экспорт','Файл сохранён.')
  except Exception as e:QMessageBox.critical(self,'Ошибка экспорта',str(e))
 def refresh_expenses(self):
  if not hasattr(self,'stable'):return
  rows=DBX.query("SELECT s.created,p.name,p.category,si.qty,si.unit_price FROM sale_items si JOIN sales s ON s.id=si.sale_id JOIN products p ON p.id=si.product_id UNION ALL SELECT s.created,x.name,'Доп. товары' category,x.qty,x.unit_price FROM sale_extra_items x JOIN sales s ON s.id=x.sale_id ORDER BY created DESC");self.stable.setRowCount(len(rows))
  for i,r in enumerate(rows):
   for j,val in enumerate([r['created'],r['name'],r['category'],str(r['qty']),money(r['unit_price'])]):self.stable.setItem(i,j,QTableWidgetItem(val))
 def add_extra(self):
  n=self.exname.text().strip()
  if not n:return
  try:DBX.run('INSERT INTO extras(name,price) VALUES(?,?)',(n,self.exprice.value()))
  except sqlite3.IntegrityError:DBX.run('UPDATE extras SET price=? WHERE name=?',(self.exprice.value(),n))
  self.exname.clear();self.refresh_extras()
 def refresh_extras(self):
  if not hasattr(self,'extable'):return
  rows=DBX.query('SELECT * FROM extras ORDER BY name');self.extable.setRowCount(len(rows))
  for i,r in enumerate(rows):
   self.extable.setItem(i,0,QTableWidgetItem(r['name']));self.extable.setItem(i,1,QTableWidgetItem(money(r['price'])));b=QPushButton('Удалить');b.clicked.connect(lambda _,eid=r['id']:self.delete_extra(eid));self.extable.setCellWidget(i,2,b)
 def delete_extra(self,eid):DBX.run('DELETE FROM extras WHERE id=?',(eid,));self.refresh_extras()
 def refresh_labels(self):
  if not hasattr(self,'ltable'):return
  rows=DBX.query('SELECT l.*,p.name product FROM labels l JOIN products p ON p.id=l.product_id ORDER BY l.created DESC');self.ltable.setRowCount(len(rows))
  for i,r in enumerate(rows):
   for j,x in enumerate([r['product'],r['name'],money(r['price']),r['barcode'] or '']):it=QTableWidgetItem(x);it.setData(Qt.UserRole,r['id']);self.ltable.setItem(i,j,it)
 def print_saved_label(self):
  r=self.ltable.currentRow()
  if r<0:return
  lid=self.ltable.item(r,0).data(Qt.UserRole);x=DBX.one('SELECT * FROM labels WHERE id=?',(lid,));self.print_label(x['name'],x['price'],x['barcode'],x['product_id'],False)
 def print_label(self,name,price,barcode,pid,save=True):
  qty,ok=QInputDialog.getInt(self,'Печать ценников','Количество копий:',1,1,1000)
  if not ok:return
  if save:DBX.run('INSERT INTO labels(product_id,name,price,barcode,created) VALUES(?,?,?,?,?)',(pid,name,price,barcode,now()));self.refresh_labels()
  printer=QPrinter(QPrinter.HighResolution);dlg=QPrintDialog(printer,self)
  if dlg.exec()!=QPrintDialog.Accepted:return
  from PySide6.QtGui import QPainter
  painter=QPainter(printer)
  for _ in range(qty):
   rect=printer.pageRect(QPrinter.DevicePixel);painter.setFont(QFont('Arial',16,QFont.Bold));painter.drawText(rect.adjusted(20,20,-20,-20),Qt.AlignCenter,name+'\n'+money(price)+'\n'+str(barcode or ''))
   if _<qty-1:printer.newPage()
  painter.end()
 def refresh_analytics(self):
  if not hasattr(self,'analtext'):return
  period=self.period.currentText() if hasattr(self,'period') else 'Месяц';days={'Неделя':7,'Месяц':30,'Квартал':90,'Год':365}.get(period,30)
  rows=DBX.query("SELECT p.category,p.name,SUM(si.qty) qty,SUM(si.qty*si.unit_price) revenue FROM sale_items si JOIN sales s ON s.id=si.sale_id JOIN products p ON p.id=si.product_id WHERE s.created>=datetime('now',?) GROUP BY p.id ORDER BY qty DESC",(f'-{days} days',))
  lines=[f'ТОП ПРОДАЖ — {period.upper()}','', 'Категорийные лидеры:']
  by={}
  for r in rows:by.setdefault(r['category'],[]).append(r)
  for cat,items in by.items():
   lines.append(f'\n{cat}:')
   for i,x in enumerate(items[:5],1):lines.append(f"  {i}. {x['name']} — {x['qty']} шт. · выручка {money(x['revenue'])}")
  if not rows:lines.append('За выбранный период продаж пока нет.')
  self.analtext.setPlainText('\n'.join(lines))
 def closeEvent(self,event):
  try:DBX.backup();DBX.c.execute('PRAGMA wal_checkpoint(FULL)')
  except:pass
  event.accept()

if __name__=='__main__':
 app=QApplication(sys.argv);app.setApplicationName(APP_NAME);w=Sima();w.show();sys.exit(app.exec())
