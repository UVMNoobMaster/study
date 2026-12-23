"""Choosing a waveform in the GUIs: dump files (VCD / FST / GHW, the .trn / .dsn of a Cadence SHM) and Cadence
database folders (.shm / .vwdb), and the message when the waveform of a session could not be read."""

import os

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QLabel, QMessageBox, QPlainTextEdit,
                               QVBoxLayout)

from ..wave import cadence

WAVE_FILTER = ('波形 (*.vcd *.fst *.ghw *.trn *.dsn);;VCD / FST / GHW (*.vcd *.fst *.ghw);;'
               'Cadence SHM の .trn / .dsn (*.trn *.dsn);;すべて (*)')


def ask_wave_file( parent ):
  """A waveform file chosen by the user ('' = cancelled); a .trn / .dsn stands for its SHM folder."""
  path, _ = QFileDialog.getOpenFileName(parent, '波形を開く', '', WAVE_FILTER)
  return os.path.abspath(path) if path else ''


def ask_cadence_folder( parent ):
  """A Cadence database folder (.shm / .vwdb) chosen by the user ('' = cancelled or not a Cadence database)."""
  path = QFileDialog.getExistingDirectory(parent, 'Cadence の波形フォルダを開く (.shm / .vwdb)')
  if( not path ):
    return ''
  kind, db = cadence.detect(path)
  if( kind is None ):
    QMessageBox.warning(parent, 'Cadence の波形フォルダではありません',
                        '%s は Cadence の波形フォルダではありません。\n\n'
                        'SHM (Xcelium / SimVision) は .trn と .dsn の入ったフォルダ (例: waves.shm)、'
                        'VWDB (Verisium Debug) は .vwdb のフォルダを選んでください。' % path)
    return ''
  return os.path.abspath(db)


def wave_label( session, reader=True ):
  """Short name of the waveform for the status bar: 'waves.shm (SHM -> VCD, simvisdbutil + pywellen)'."""
  w = session.wave
  conv = getattr(w, 'converted', None)
  if( conv is not None ):
    return '%s (%s → VCD、%s)' % (os.path.basename(conv.db), w.format, w.reader)
  name = os.path.basename(session.cfg.wave)
  return '%s (%s)' % (name, w.reader) if reader else name


def wave_failure( session ):
  """Why the waveform given in the session could not be read, or None when it was read (or none was given)."""
  if( not session.cfg.wave or session.wave is not None or getattr(session, 'pseudo', None) is not None ):
    return None
  if( getattr(session, 'wave_error', '') ):
    return session.wave_error
  msgs = [e[len('waveform: '):] for e in session.errors if e.startswith('waveform: ')]
  return '\n\n'.join(msgs) or '原因が分かりません (ログのタブを見てください)'


class WaveFailureDialog( QDialog ):
  """Why the waveform could not be read and how to fix it (not modal: the viewer stays usable)."""

  def __init__( self, parent, path, message ):
    super().__init__(parent)
    self.setWindowTitle('波形を読めませんでした')
    self.setModal(False)
    lay = QVBoxLayout(self)
    head = QLabel('波形 <b>%s</b> を読めませんでした。波形なしで表示しています。' % path.replace('<', '&lt;'))
    head.setWordWrap(True)
    lay.addWidget(head)
    self.text = QPlainTextEdit(message)
    self.text.setReadOnly(True)
    self.text.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
    lay.addWidget(self.text)
    buttons = QDialogButtonBox(QDialogButtonBox.Close)
    buttons.button(QDialogButtonBox.Close).setText('閉じる')
    buttons.rejected.connect(self.close)
    lay.addWidget(buttons)
    self.resize(860, 420)


def show_wave_failure( parent, session ):
  """The dialog (not modal) when the waveform of the session could not be read; returns it (None = it was read)."""
  msg = wave_failure(session)
  if( msg is None ):
    return None
  box = WaveFailureDialog(parent, session.cfg.wave, msg[-6000:])
  box.show()
  return box
