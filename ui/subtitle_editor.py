"""
字幕编辑窗口
提供专业的字幕编辑界面
"""
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem,
    QPushButton, QLabel, QFileDialog, QMessageBox, QHeaderView,
    QAbstractItemView, QLineEdit, QDoubleSpinBox, QTextEdit
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from typing import List, Optional
from core.subtitle import SubtitleItem, SubtitleWriter


class SubtitleEditor(QDialog):
    """字幕编辑对话框"""
    
    # 信号：字幕已保存
    saved = Signal(str)  # 保存的文件路径
    
    def __init__(self, subtitles: List[SubtitleItem], parent=None):
        """
        初始化字幕编辑器
        
        Args:
            subtitles: 字幕列表
            parent: 父窗口
        """
        super().__init__(parent)
        self.subtitles = subtitles.copy()
        self.setup_ui()
        self.load_subtitles()
    
    def setup_ui(self):
        """设置UI"""
        self.setWindowTitle("字幕编辑器")
        self.setMinimumSize(900, 600)
        
        layout = QVBoxLayout(self)
        
        # 标题
        title = QLabel("字幕编辑")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        layout.addWidget(title)
        
        # 表格
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["序号", "开始时间", "结束时间", "字幕文本"])
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)  # 支持多选
        self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table)
        
        # 按钮区域
        btn_layout = QHBoxLayout()
        
        # 添加行
        self.btn_add = QPushButton("添加行")
        self.btn_add.clicked.connect(self.add_row)
        btn_layout.addWidget(self.btn_add)
        
        # 删除行
        self.btn_delete = QPushButton("删除行")
        self.btn_delete.clicked.connect(self.delete_row)
        btn_layout.addWidget(self.btn_delete)
        
        btn_layout.addStretch()
        
        # 保存为SRT
        self.btn_save_srt = QPushButton("保存为SRT")
        self.btn_save_srt.clicked.connect(self.save_as_srt)
        btn_layout.addWidget(self.btn_save_srt)
        
        # 保存为ASS
        self.btn_save_ass = QPushButton("保存为ASS")
        self.btn_save_ass.clicked.connect(self.save_as_ass)
        btn_layout.addWidget(self.btn_save_ass)
        
        # 关闭
        self.btn_close = QPushButton("关闭")
        self.btn_close.clicked.connect(self.close)
        btn_layout.addWidget(self.btn_close)
        
        layout.addLayout(btn_layout)
    
    def load_subtitles(self):
        """加载字幕到表格"""
        self.table.setRowCount(len(self.subtitles))
        
        for i, item in enumerate(self.subtitles):
            # 序号
            index_item = QTableWidgetItem(str(item.index))
            index_item.setFlags(index_item.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, index_item)
            
            # 开始时间
            start_item = QTableWidgetItem(self._format_time(item.start))
            self.table.setItem(i, 1, start_item)
            
            # 结束时间
            end_item = QTableWidgetItem(self._format_time(item.end))
            self.table.setItem(i, 2, end_item)
            
            # 字幕文本
            text_item = QTableWidgetItem(item.text)
            self.table.setItem(i, 3, text_item)
    
    def _format_time(self, seconds: float) -> str:
        """格式化时间为 HH:MM:SS.mmm"""
        hours = int(seconds // 3600)
        minutes = int((seconds % 3600) // 60)
        secs = int(seconds % 60)
        millis = int((seconds % 1) * 1000)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"
    
    def _parse_time(self, time_str: str) -> float:
        """解析时间字符串为秒数"""
        try:
            parts = time_str.split(':')
            if len(parts) == 3:
                hours = int(parts[0])
                minutes = int(parts[1])
                sec_parts = parts[2].split('.')
                secs = int(sec_parts[0])
                millis = int(sec_parts[1]) if len(sec_parts) > 1 else 0
                return hours * 3600 + minutes * 60 + secs + millis / 1000.0
        except:
            pass
        return 0.0
    
    def add_row(self):
        """添加新行（在选中行前面或后面）"""
        # 获取选中的行
        selected_rows = set()
        for item in self.table.selectedItems():
            selected_rows.add(item.row())
        
        # 检查是否只选中了一行
        if len(selected_rows) == 0:
            # 没有选中行，在末尾添加
            insert_row = self.table.rowCount()
            position = "后面"
        elif len(selected_rows) > 1:
            # 选中了多行，提示只能选中一行
            QMessageBox.warning(self, "提示", "添加字幕时只能选中一行，请先取消其他选择")
            return
        else:
            # 只选中了一行，弹出对话框选择在前面还是后面
            current_row = list(selected_rows)[0]
            msg_box = QMessageBox(self)
            msg_box.setWindowTitle("选择位置")
            msg_box.setText(f"要在第 {current_row + 1} 行的前面还是后面添加？")
            btn_before = msg_box.addButton("前面", QMessageBox.YesRole)
            btn_after = msg_box.addButton("后面", QMessageBox.NoRole)
            btn_cancel = msg_box.addButton("取消", QMessageBox.RejectRole)
            msg_box.setDefaultButton(btn_before)
            
            reply = msg_box.exec()
            
            if msg_box.clickedButton() == btn_cancel:
                return
            elif msg_box.clickedButton() == btn_before:
                # 在前面添加
                insert_row = current_row
                position = "前面"
            elif msg_box.clickedButton() == btn_after:
                # 在后面添加
                insert_row = current_row + 1
                position = "后面"
            else:
                return
        
        self.table.insertRow(insert_row)
        
        # 计算新行的默认时间
        if insert_row > 0:
            prev_end_item = self.table.item(insert_row - 1, 2)
            if prev_end_item:
                prev_end = self._parse_time(prev_end_item.text())
                start_time = prev_end + 0.5
                end_time = start_time + 2.0
            else:
                start_time = 0.0
                end_time = 2.0
        else:
            start_time = 0.0
            end_time = 2.0
        
        # 序号
        index_item = QTableWidgetItem(str(insert_row + 1))
        index_item.setFlags(index_item.flags() & ~Qt.ItemIsEditable)
        self.table.setItem(insert_row, 0, index_item)
        
        # 开始时间
        start_item = QTableWidgetItem(self._format_time(start_time))
        self.table.setItem(insert_row, 1, start_item)
        
        # 结束时间
        end_item = QTableWidgetItem(self._format_time(end_time))
        self.table.setItem(insert_row, 2, end_item)
        
        # 字幕文本
        text_item = QTableWidgetItem("")
        self.table.setItem(insert_row, 3, text_item)
        
        # 重新编号
        for i in range(self.table.rowCount()):
            self.table.item(i, 0).setText(str(i + 1))
        
        # 选中新添加的行
        self.table.selectRow(insert_row)
    
    def delete_row(self):
        """删除选中行（支持多选）"""
        # 获取所有选中的行（按行号倒序排列，避免删除时索引变化）
        selected_rows = set()
        for item in self.table.selectedItems():
            selected_rows.add(item.row())
        
        if not selected_rows:
            QMessageBox.warning(self, "提示", "请先选择要删除的行")
            return
        
        # 按行号倒序排列，从后往前删除，避免索引变化
        sorted_rows = sorted(selected_rows, reverse=True)
        count = len(sorted_rows)
        
        # 确认删除
        if count == 1:
            message = f"确定要删除第 {sorted_rows[0] + 1} 行吗？"
        else:
            message = f"确定要删除选中的 {count} 行吗？"
        
        reply = QMessageBox.question(
            self, "确认删除", message,
            QMessageBox.Yes | QMessageBox.No
        )
        
        if reply == QMessageBox.Yes:
            # 从后往前删除，避免索引变化
            for row in sorted_rows:
                self.table.removeRow(row)
            
            # 重新编号
            for i in range(self.table.rowCount()):
                self.table.item(i, 0).setText(str(i + 1))
    
    def get_subtitles(self) -> List[SubtitleItem]:
        """从表格获取字幕列表"""
        subtitles = []
        for i in range(self.table.rowCount()):
            try:
                index = int(self.table.item(i, 0).text())
                start = self._parse_time(self.table.item(i, 1).text())
                end = self._parse_time(self.table.item(i, 2).text())
                text = self.table.item(i, 3).text()
                
                if text.strip():  # 只添加非空字幕
                    subtitles.append(SubtitleItem(
                        index=index,
                        start=start,
                        end=end,
                        text=text
                    ))
            except Exception as e:
                print(f"解析第{i+1}行失败: {e}")
        
        return subtitles
    
    def save_as_srt(self):
        """保存为SRT格式"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存SRT文件", "", "SRT Files (*.srt)"
        )
        if file_path:
            try:
                subtitles = self.get_subtitles()
                SubtitleWriter.write_srt(subtitles, file_path)
                QMessageBox.information(self, "成功", f"已保存到: {file_path}")
                self.saved.emit(file_path)
            except Exception as e:
                QMessageBox.critical(self, "错误", f"保存失败: {e}")
    
    def save_as_ass(self):
        """保存为ASS格式"""
        file_path, _ = QFileDialog.getSaveFileName(
            self, "保存ASS文件", "", "ASS Files (*.ass)"
        )
        if file_path:
            try:
                subtitles = self.get_subtitles()
                SubtitleWriter.write_ass(subtitles, file_path)
                QMessageBox.information(self, "成功", f"已保存到: {file_path}")
                self.saved.emit(file_path)
            except Exception as e:
                QMessageBox.critical(self, "错误", f"保存失败: {e}")

