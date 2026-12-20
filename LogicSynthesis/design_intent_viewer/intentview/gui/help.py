"""Help window (F1): the topics on the left and the text on the right (Japanese)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QSplitter, QTextBrowser, QTreeWidget, QTreeWidgetItem, QVBoxLayout


class HelpDialog( QDialog ):
  """Non-modal help.  sections = [(key, title, html starting with <a name="key">)]; a title that starts with two
  spaces is a sub-topic of the topic before it."""

  def __init__( self, title, sections, parent=None ):
    super().__init__(parent)
    self.setWindowTitle(title)
    self.setModal(False)
    self.resize(1100, 760)
    self.keys = []
    self.items = {}
    lay = QVBoxLayout(self)
    lay.setContentsMargins(4, 4, 4, 4)
    split = QSplitter(Qt.Horizontal)
    self.topics = QTreeWidget()
    self.topics.setHeaderHidden(True)
    self.topics.setIndentation(14)
    self.browser = QTextBrowser()
    self.browser.setOpenExternalLinks(True)
    self.browser.setOpenLinks(True)
    parent_item = None
    for key, label, _ in sections:
      sub = label.startswith('  ') and parent_item is not None
      it = QTreeWidgetItem(parent_item if sub else self.topics, [label.strip()])
      it.setData(0, Qt.UserRole, key)
      it.setToolTip(0, label.strip())
      if( not sub ):
        parent_item = it
      self.keys.append(key)
      self.items[key] = it
    self.topics.expandAll()
    self.browser.setHtml('<div style="font-size:10pt">%s</div>' % ''.join(h for _, _, h in sections))
    split.addWidget(self.topics)
    split.addWidget(self.browser)
    split.setStretchFactor(0, 0)
    split.setStretchFactor(1, 1)
    split.setSizes([330, 770])
    lay.addWidget(split)
    self.topics.currentItemChanged.connect(self._item_changed)

  def _item_changed( self, cur, prev ):
    if( cur is not None ):
      self.browser.scrollToAnchor(cur.data(0, Qt.UserRole))

  def current_key( self ):
    it = self.topics.currentItem()
    return it.data(0, Qt.UserRole) if it is not None else None

  def show_topic( self, key=None ):
    """Show the window at a topic (the first one when key is unknown)."""
    key = key if key in self.items else (self.keys[0] if self.keys else None)
    self.show()
    self.raise_()
    self.activateWindow()
    if( key is not None ):
      self.topics.setCurrentItem(self.items[key])
      self.browser.scrollToAnchor(key)
