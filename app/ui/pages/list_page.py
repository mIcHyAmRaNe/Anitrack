from __future__ import annotations

from PyQt6.QtCore import QEvent, QSize, Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QSizePolicy,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    Action,
    BodyLabel,
    CaptionLabel,
    ComboBox,
    FlowLayout,
    IconWidget,
    ImageLabel,
    MessageBox,
    RoundMenu,
    SearchLineEdit,
    StrongBodyLabel,
    TableWidget,
    TitleLabel,
    ToolTipFilter,
    TransparentToolButton,
)

from ...config.app_config import AppConfig
from ...models.anime import Anime, AnimeStatus
from ...models.library import get_library
from ...services.image_cache import image_loader
from ..actions import (
    current_status,
    make_pill_badge,
    remove_from_library,
    set_favorite,
    set_status,
    short_airing_label,
)
from ..signal_bus import signalBus

_EMPTY_FILTERS: dict[AnimeStatus, str] = {
    AnimeStatus.WATCHING: "You're not watching anything yet.",
    AnimeStatus.COMPLETED: "No completed anime yet.",
    AnimeStatus.ON_HOLD: "Nothing on hold.",
    AnimeStatus.PLAN: "No anime in your plan.",
    AnimeStatus.DROPPED: "No dropped anime.",
}


def _centered_widget(
    child: QWidget,
    margins=(8, 0, 8, 0),
    *,
    min_h: int | None = None,
) -> QWidget:
    holder = QWidget()
    holder.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
    if min_h is not None and min_h > 0:
        holder.setMinimumHeight(min_h)
    layout = QHBoxLayout(holder)
    layout.setContentsMargins(*margins)
    layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
    layout.addWidget(child)
    return holder


class _ThumbLabel(ImageLabel):
    def __init__(self, url: str, parent: QWidget | None = None) -> None:  # type: ignore[override]
        super().__init__(parent)
        self._url = url
        theme = AppConfig.theme()
        self.setFixedSize(
            theme.get("ui", "pages", "list", "thumb_size", "width", default=50),
            theme.get("ui", "pages", "list", "thumb_size", "height", default=70),
        )
        self.setScaledContents(False)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if url:
            image_loader().load(url, callback=self._on_image)

    def _on_image(self, url: str, pix) -> None:
        if url == self._url:
            self.setPixmap(
                pix.scaled(
                    self.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )


class _CenteredItem(QTableWidgetItem):
    def __init__(self, text: str) -> None:
        super().__init__(text)
        self.setTextAlignment(
            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignHCenter
        )


def _badge_cell(text: str, role: str, row_height: int) -> QWidget:
    if not text:
        fallback = BodyLabel("\u2014")
        fallback.setAlignment(Qt.AlignmentFlag.AlignCenter)
        return _centered_widget(fallback, min_h=row_height)
    badge = make_pill_badge(text, role)
    return _centered_widget(badge, min_h=row_height)


class ListPage(QWidget):
    def __init__(
        self,
        status: AnimeStatus,
        parent: QWidget | None = None,
        *,
        object_name: str | None = None,
    ) -> None:
        super().__init__(parent)
        if not isinstance(status, AnimeStatus):
            raise ValueError("status must be an AnimeStatus enum value")
        self._status = status
        self._all_items: list[Anime] = []
        self._table_items: list[Anime] = []
        self._selection_mode = False
        self._selected_ids: set[int] = set()
        self._filter_visible = True
        # Fingerprint of the last fully-rendered data set. Used to skip the
        # expensive table rebuild when only selection state changed.
        self._rendered_data_key: tuple[int, ...] = ()
        self._rendered_selection: dict[int, bool] = {}
        self.setObjectName(object_name or f"listInterface_{status.value}")

        theme = AppConfig.theme()
        icon_sz = theme.get("ui", "tool_button_icon_size", default=20)
        self._icon_sz = icon_sz

        headerRow = QHBoxLayout()
        self.titleLabel = TitleLabel(status.label, self)
        self.countLabel = StrongBodyLabel("", self)
        headerRow.addWidget(self.titleLabel)
        headerRow.addStretch(1)
        headerRow.addWidget(self.countLabel)

        self.searchEdit = SearchLineEdit(self)
        self.searchEdit.setPlaceholderText("Search in library...")
        self.searchEdit.setFixedWidth(
            theme.get("ui", "pages", "list", "search_width", default=260)
        )
        self.searchEdit.setClearButtonEnabled(True)
        self.searchEdit.textChanged.connect(self._apply_filters)

        self.typeCombo = ComboBox(self)
        self.typeCombo.setPlaceholderText("Type")
        self.typeCombo.addItem("All Types", userData="")
        self.typeCombo.setMinimumWidth(
            theme.get("ui", "pages", "list", "filter", "type_min_width", default=110)
        )
        self.typeCombo.currentIndexChanged.connect(self._apply_filters)

        self.genreCombo = ComboBox(self)
        self.genreCombo.setPlaceholderText("Genre")
        self.genreCombo.addItem("All Genres", userData="")
        self.genreCombo.setMinimumWidth(
            theme.get("ui", "pages", "list", "filter", "genre_min_width", default=120)
        )
        self.genreCombo.currentIndexChanged.connect(self._apply_filters)

        self.statusFilterCombo = ComboBox(self)
        self.statusFilterCombo.setPlaceholderText("Status")
        self.statusFilterCombo.addItem("Any Status", userData="")
        for s in ["Airing", "Finished Airing", "Currently Airing", "Not yet aired"]:
            self.statusFilterCombo.addItem(s, userData=s)
        self.statusFilterCombo.setMinimumWidth(
            theme.get("ui", "pages", "list", "filter", "status_min_width", default=120)
        )
        self.statusFilterCombo.currentIndexChanged.connect(self._apply_filters)

        self.scoreCombo = ComboBox(self)
        self.scoreCombo.setPlaceholderText("Min Score")
        self.scoreCombo.addItem("Any Score", userData="")
        for s in [9, 8, 7, 6, 5]:
            self.scoreCombo.addItem(f"{s}+", userData=str(s))
        self.scoreCombo.setMinimumWidth(
            theme.get("ui", "pages", "list", "filter", "score_min_width", default=110)
        )
        self.scoreCombo.currentIndexChanged.connect(self._apply_filters)

        self.resetBtn = TransparentToolButton(
            AppConfig.themed_icon("ArrowReset.svg"), self
        )
        self.resetBtn.setToolTip("Reset filters")
        self.resetBtn.installEventFilter(ToolTipFilter(self.resetBtn, 300))
        self.resetBtn.setIconSize(QSize(icon_sz, icon_sz))
        self.resetBtn.clicked.connect(self._reset_filters)

        self.toggleFilterBtn = TransparentToolButton(
            AppConfig.themed_icon("Filter.svg"), self
        )
        self.toggleFilterBtn.setToolTip("Toggle filters")
        self.toggleFilterBtn.installEventFilter(
            ToolTipFilter(self.toggleFilterBtn, 300)
        )
        self.toggleFilterBtn.setIconSize(QSize(icon_sz, icon_sz))
        self.toggleFilterBtn.clicked.connect(self._toggle_filters)

        self.selectBtn = TransparentToolButton(self)
        self.selectBtn.setCheckable(True)
        self.selectBtn.setIcon(AppConfig.themed_icon("Multiselect.svg"))
        self.selectBtn.setToolTip("Toggle selection mode")
        self.selectBtn.setProperty("role", "selectBtn")
        self.selectBtn.installEventFilter(ToolTipFilter(self.selectBtn, 300))
        self.selectBtn.setIconSize(QSize(icon_sz, icon_sz))
        self.selectBtn.toggled.connect(self._on_select_toggled)

        searchRow = QHBoxLayout()
        searchRow.setSpacing(
            theme.get("ui", "pages", "list", "filter_spacing", default=8)
        )
        searchRow.addWidget(self.searchEdit)
        searchRow.addStretch(1)
        searchRow.addWidget(self.toggleFilterBtn)
        searchRow.addWidget(self.selectBtn)

        self.toggleSelectAllBtn = TransparentToolButton(self)
        self.toggleSelectAllBtn.setCheckable(True)
        self.toggleSelectAllBtn.setIcon(AppConfig.themed_icon("SelectAllOff.svg"))
        self.toggleSelectAllBtn.setToolTip("Select / Deselect all")
        self.toggleSelectAllBtn.setProperty("role", "selectAllBtn")
        self.toggleSelectAllBtn.installEventFilter(
            ToolTipFilter(self.toggleSelectAllBtn, 300)
        )
        self.toggleSelectAllBtn.setIconSize(QSize(icon_sz, icon_sz))
        self.toggleSelectAllBtn.toggled.connect(self._on_toggle_select_all)
        self.toggleSelectAllBtn.setVisible(False)

        self.deleteSelectedBtn = TransparentToolButton(
            AppConfig.themed_icon("Delete.svg"), self
        )
        self.deleteSelectedBtn.setToolTip("Delete selected")
        self.deleteSelectedBtn.setProperty("role", "deleteSelectedBtn")
        self.deleteSelectedBtn.installEventFilter(
            ToolTipFilter(self.deleteSelectedBtn, 300)
        )
        self.deleteSelectedBtn.setIconSize(QSize(icon_sz, icon_sz))
        self.deleteSelectedBtn.clicked.connect(self._delete_selected)
        self.deleteSelectedBtn.setVisible(False)

        selectionSeparator = QFrame(self)
        selectionSeparator.setFrameShape(QFrame.Shape.VLine)
        selectionSeparator.setVisible(False)
        self.selectionSeparator = selectionSeparator

        filterRow = FlowLayout(needAni=False)
        filterRow.setSpacing(
            theme.get("ui", "pages", "list", "filter_spacing", default=8)
        )
        filterRow.addWidget(self.typeCombo)
        filterRow.addWidget(self.genreCombo)
        filterRow.addWidget(self.statusFilterCombo)
        filterRow.addWidget(self.scoreCombo)
        filterRow.addWidget(self.resetBtn)

        filterWrapper = QHBoxLayout()
        filterWrapper.addLayout(filterRow, 1)
        filterWrapper.addStretch()
        filterWrapper.addWidget(selectionSeparator)
        filterWrapper.addWidget(self.toggleSelectAllBtn)
        filterWrapper.addWidget(self.deleteSelectedBtn)

        self.table = TableWidget(self)
        self.table.setBorderVisible(True)
        self.table.setBorderRadius(
            theme.get("ui", "pages", "list", "table_radius", default=8)
        )
        self.table.setWordWrap(False)
        self.table.setRowCount(0)
        self.table.setColumnCount(8)
        self.table.setHorizontalHeaderLabels(
            ["", "", "Title", "Type", "Score", "Airing", "Progress", ""]
        )
        self._cw = [48, 70, 0, 90, 80, 150, 100, 48]
        self.table.setColumnWidth(0, self._cw[0])
        self.table.setColumnWidth(1, self._cw[1])
        self.table.setColumnWidth(2, 260)
        self.table.setColumnWidth(3, self._cw[3])
        self.table.setColumnWidth(4, self._cw[4])
        self.table.setColumnWidth(5, self._cw[5])
        self.table.setColumnWidth(6, self._cw[6])
        self.table.setColumnWidth(7, self._cw[7])
        self.table.setEditTriggers(TableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(TableWidget.SelectionMode.NoSelection)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        hdr = self.table.horizontalHeader()
        if hdr is not None:
            for col in (0, 1, 3, 4, 5, 6, 7):
                hdr.setSectionResizeMode(col, QHeaderView.ResizeMode.Fixed)
            hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
            hdr.setDefaultAlignment(
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
            )

        self._row_height = theme.get(
            "ui", "pages", "list", "default_row_height", default=82
        )
        v_header = self.table.verticalHeader()
        if v_header is not None:
            v_header.setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
            v_header.setDefaultSectionSize(self._row_height)

        self.table.cellClicked.connect(self._on_cell_clicked)
        self.table.installEventFilter(self)

        self.emptyLabel = CaptionLabel("", self.table)
        self.emptyLabel.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.emptyLabel.hide()

        v = QVBoxLayout(self)
        v.setContentsMargins(
            theme.get("ui", "pages", "list", "page_padding", "l", default=36),
            theme.get("ui", "pages", "list", "page_padding", "t", default=28),
            theme.get("ui", "pages", "list", "page_padding", "r", default=36),
            theme.get("ui", "pages", "list", "page_padding", "b", default=28),
        )
        v.setSpacing(theme.get("ui", "pages", "list", "page_spacing", default=12))
        v.addLayout(headerRow)
        v.addLayout(searchRow)
        v.addLayout(filterWrapper)
        v.addWidget(self.table, 1)

        signalBus.libraryChanged.connect(self.refresh)
        self.refresh()

    def showEvent(self, a0) -> None:
        super().showEvent(a0)
        self.refresh()

    def refresh(self) -> None:
        self._all_items = get_library().in_status(self._status)
        self._selected_ids &= {a.mal_id for a in self._all_items}
        self._populate_filter_options()
        self._apply_filters()

    def _populate_filter_options(self) -> None:
        types = sorted({a.anime_type for a in self._all_items if a.anime_type})
        genres = sorted({g for a in self._all_items for g in a.genres})
        current_type = self.typeCombo.currentData()
        current_genre = self.genreCombo.currentData()

        self.typeCombo.blockSignals(True)
        self.typeCombo.clear()
        self.typeCombo.addItem("All Types", userData="")
        for t in types:
            self.typeCombo.addItem(t, userData=t)
        if current_type:
            idx = self.typeCombo.findData(current_type)
            if idx >= 0:
                self.typeCombo.setCurrentIndex(idx)
        self.typeCombo.blockSignals(False)

        self.genreCombo.blockSignals(True)
        self.genreCombo.clear()
        self.genreCombo.addItem("All Genres", userData="")
        for g in genres:
            self.genreCombo.addItem(g, userData=g)
        if current_genre:
            idx = self.genreCombo.findData(current_genre)
            if idx >= 0:
                self.genreCombo.setCurrentIndex(idx)
        self.genreCombo.blockSignals(False)

    def _apply_filters(self) -> None:
        query = self.searchEdit.text().strip().lower()
        selected_type = self.typeCombo.currentData()
        selected_genre = self.genreCombo.currentData()
        selected_status = self.statusFilterCombo.currentData()
        min_score = self.scoreCombo.currentData()

        items = self._all_items
        if query:
            items = [a for a in items if query in (a.title or "").lower()]
        if selected_type:
            items = [a for a in items if a.anime_type == selected_type]
        if selected_genre:
            items = [a for a in items if selected_genre in a.genres]
        if selected_status:
            items = [a for a in items if a.status == selected_status]
        if min_score:
            try:
                threshold = int(min_score)
                items = [
                    a for a in items if a.score is not None and a.score >= threshold
                ]
            except ValueError:
                pass

        items.sort(key=lambda a: (not a.favorite, -(a.score or 0)))
        self._table_items = items
        self._populate_table(items)

        n = len(items)
        self.countLabel.setText(f"{n} anime{'s' if n != 1 else ''}")
        if n == 0:
            self.emptyLabel.setText(
                "No matches found." if query else _EMPTY_FILTERS[self._status]
            )
            self.emptyLabel.resize(self.table.size())
            self.emptyLabel.show()
        else:
            self.emptyLabel.hide()

    def _reset_filters(self) -> None:
        self.searchEdit.clear()
        self.typeCombo.setCurrentIndex(0)
        self.genreCombo.setCurrentIndex(0)
        self.statusFilterCombo.setCurrentIndex(0)
        self.scoreCombo.setCurrentIndex(0)

    def _toggle_filters(self) -> None:
        self._filter_visible = not self._filter_visible
        for w in (
            self.typeCombo,
            self.genreCombo,
            self.statusFilterCombo,
            self.scoreCombo,
            self.resetBtn,
        ):
            w.setVisible(self._filter_visible)

    def _on_select_toggled(self, checked: bool) -> None:
        self._selection_mode = checked
        if checked:
            self.toggleSelectAllBtn.blockSignals(True)
            self.toggleSelectAllBtn.setChecked(False)
            self.toggleSelectAllBtn.setIcon(AppConfig.themed_icon("SelectAllOff.svg"))
            self.toggleSelectAllBtn.blockSignals(False)
            self._update_delete_button()
        else:
            self._selected_ids.clear()
        self.selectionSeparator.setVisible(checked)
        self.toggleSelectAllBtn.setVisible(checked)
        self.deleteSelectedBtn.setVisible(checked)
        self._populate_table(self._table_items)

    def _on_toggle_select_all(self, checked: bool) -> None:
        self.toggleSelectAllBtn.setIcon(
            AppConfig.themed_icon("SelectAllOn.svg" if checked else "SelectAllOff.svg")
        )
        if checked:
            self._selected_ids = {a.mal_id for a in self._table_items}
        else:
            self._selected_ids.clear()
        self._update_delete_button()
        self._populate_table(self._table_items)

    def _enter_selection_mode(self) -> None:
        self.selectBtn.setChecked(True)

    def _exit_selection_mode(self) -> None:
        self.selectBtn.setChecked(False)

    def _update_delete_button(self) -> None:
        self.deleteSelectedBtn.setEnabled(len(self._selected_ids) > 0)

    def _delete_selected(self) -> None:
        if not self._selected_ids:
            return
        n = len(self._selected_ids)
        msgBox = MessageBox(
            "Remove Anime?",
            f"Remove {n} anime{'s' if n != 1 else ''} from your library?\n\nThis cannot be undone.",
            self,
        )
        msgBox.yesSignal.connect(self._do_delete_selected)
        msgBox.exec()

    def _do_delete_selected(self) -> None:
        lib = get_library()
        for mal_id in list(self._selected_ids):
            anime = lib.get(mal_id)
            if anime is not None:
                remove_from_library(anime)
            else:
                lib.remove(mal_id)
        self._selected_ids.clear()

    def eventFilter(self, a0, a1) -> bool:
        if a0 is self.table and a1 is not None and a1.type() == QEvent.Type.Resize:
            if self.emptyLabel.isVisible():
                hdr = self.table.horizontalHeader()
                body_top = hdr.height() if hdr is not None and hdr.isVisible() else 30
                self.emptyLabel.setGeometry(
                    0, body_top, self.table.width(), self.table.height() - body_top
                )
        return super().eventFilter(a0, a1)

    def _populate_table(self, items: list[Anime]) -> None:
        data_key = tuple(a.mal_id for a in items)
        # If row order/contents haven't changed, only sync the checkbox
        # column instead of rebuilding every cell widget.
        if (
            len(data_key) == len(self._rendered_data_key)
            and data_key == self._rendered_data_key
        ):
            self.table.setColumnHidden(0, not self._selection_mode)
            self._refresh_selection(items)
            return
        self.table.setRowCount(len(items))
        theme = AppConfig.theme()

        for row, anime in enumerate(items):
            is_selected = anime.mal_id in self._selected_ids

            cb_icon = IconWidget(
                AppConfig.themed_icon(
                    "CheckboxChecked.svg" if is_selected else "CheckboxUnchecked.svg"
                ),
                self,
            )
            cb_icon.setFixedSize(20, 20)
            self.table.setCellWidget(
                row,
                0,
                _centered_widget(cb_icon, min_h=self._row_height),
            )

            thumb_host = QWidget()
            thumb_host.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
            thumb_host.setMinimumHeight(self._row_height)
            thumb_layout = QHBoxLayout(thumb_host)
            thumb_layout.setContentsMargins(
                theme.get(
                    "ui", "pages", "list", "cell", "thumb_padding", "l", default=6
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "thumb_padding", "t", default=4
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "thumb_padding", "r", default=6
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "thumb_padding", "b", default=4
                ),
            )
            thumb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            thumb_layout.addWidget(_ThumbLabel(anime.image_url))
            self.table.setCellWidget(row, 1, thumb_host)

            title_widget = QWidget()
            title_widget.setSizePolicy(
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
            )
            title_widget.setMinimumHeight(self._row_height)
            title_layout = QVBoxLayout(title_widget)
            title_layout.setContentsMargins(
                theme.get(
                    "ui", "pages", "list", "cell", "title_padding", "l", default=12
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "title_padding", "t", default=6
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "title_padding", "r", default=12
                ),
                theme.get(
                    "ui", "pages", "list", "cell", "title_padding", "b", default=6
                ),
            )
            title_layout.setSpacing(
                theme.get("ui", "pages", "list", "cell", "title_spacing", default=2)
            )
            title_layout.addStretch(1)

            title_label = StrongBodyLabel(anime.title or "Unknown")
            title_label.setWordWrap(False)
            title_label.setAlignment(
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
            )
            title_layout.addWidget(title_label, 0, Qt.AlignmentFlag.AlignHCenter)
            title_layout.setAlignment(title_label, Qt.AlignmentFlag.AlignHCenter)

            if anime.favorite:
                fav_label = StrongBodyLabel("\u2665 Favorite")
                fav_label.setAlignment(
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
                )
                title_layout.addWidget(fav_label, 0, Qt.AlignmentFlag.AlignHCenter)
                title_layout.setAlignment(fav_label, Qt.AlignmentFlag.AlignHCenter)

            title_layout.addStretch(1)

            self.table.setCellWidget(row, 2, title_widget)

            self.table.setCellWidget(
                row, 3, _badge_cell(anime.anime_type, "type", self._row_height)
            )
            self.table.setItem(
                row,
                4,
                _CenteredItem(f"\u2605 {anime.score:.2f}" if anime.score else "\u2014"),
            )
            self.table.setCellWidget(
                row,
                5,
                _badge_cell(
                    short_airing_label(anime.status), "status", self._row_height
                ),
            )

            prog_text = f"{anime.progress}"
            if anime.episodes:
                badge_text = f"{anime.progress} / {anime.episodes} eps"
                self.table.setCellWidget(
                    row, 6, _badge_cell(badge_text, "episodes", self._row_height)
                )
            else:
                self.table.setItem(row, 6, _CenteredItem(prog_text))

            menu_btn = TransparentToolButton(
                AppConfig.themed_icon("MoreVertical.svg"), self
            )
            menu_btn_size = theme.get(
                "ui", "pages", "list", "cell", "menu_btn_size", default=32
            )
            menu_btn.setFixedSize(menu_btn_size, menu_btn_size)
            menu_btn.setIconSize(QSize(self._icon_sz, self._icon_sz))
            menu_btn.setProperty("role", "rowMenu")
            menu_btn.clicked.connect(
                lambda *_, a=anime, b=menu_btn: self._show_row_menu(a, b)
            )
            self.table.setCellWidget(
                row,
                7,
                _centered_widget(
                    menu_btn, margins=(0, 0, 0, 0), min_h=self._row_height
                ),
            )

        self.table.setColumnHidden(0, not self._selection_mode)
        for row in range(self.table.rowCount()):
            self.table.setRowHeight(row, self._row_height)

        # Cache fingerprints so future selection toggles can skip the
        # expensive cell-widget rebuild above.
        self._rendered_data_key = data_key
        self._rendered_selection = {
            a.mal_id: (a.mal_id in self._selected_ids) for a in items
        }

    def _refresh_selection(self, items: list[Anime]) -> None:
        """Update only the checkbox column for rows whose selection flipped."""
        for row, anime in enumerate(items):
            is_selected = anime.mal_id in self._selected_ids
            if self._rendered_selection.get(anime.mal_id) == is_selected:
                continue
            self._rendered_selection[anime.mal_id] = is_selected
            cb_icon = IconWidget(
                AppConfig.themed_icon(
                    "CheckboxChecked.svg" if is_selected else "CheckboxUnchecked.svg"
                ),
                self,
            )
            cb_icon.setFixedSize(20, 20)
            self.table.setCellWidget(
                row,
                0,
                _centered_widget(cb_icon, min_h=self._row_height),
            )

    def _on_cell_clicked(self, row: int, col: int) -> None:
        if not (0 <= row < len(self._table_items)):
            return
        anime = self._table_items[row]
        if self._selection_mode:
            if anime.mal_id in self._selected_ids:
                self._selected_ids.discard(anime.mal_id)
            else:
                self._selected_ids.add(anime.mal_id)
            self._update_delete_button()
            self._populate_table(self._table_items)
        elif col in (1, 2):
            signalBus.openAnimeDetail.emit(anime)

    def _show_row_menu(self, anime: Anime, btn) -> None:
        menu = RoundMenu(parent=self)
        if self._selection_mode:
            menu.addAction(
                Action(
                    AppConfig.themed_icon("CheckboxChecked.svg")
                    if anime.mal_id in self._selected_ids
                    else AppConfig.themed_icon("CheckboxUnchecked.svg"),
                    "Deselect" if anime.mal_id in self._selected_ids else "Select",
                    triggered=lambda: self._toggle_row_selection(anime),
                )
            )
            menu.addSeparator()
        else:
            menu.addAction(
                Action(
                    AppConfig.themed_icon("CheckboxUnchecked.svg"),
                    "Select",
                    triggered=lambda: self._begin_selection_with(anime),
                )
            )
            menu.addSeparator()
        status_menu = RoundMenu("Change status", self)
        cur_status = current_status(anime)
        for s in AnimeStatus:
            act = Action(s.label, triggered=lambda checked, st=s: set_status(anime, st))
            act.setCheckable(True)
            act.setChecked(cur_status == s)
            status_menu.addAction(act)
        menu.addMenu(status_menu)
        menu.addSeparator()
        remove_act = Action(
            "Remove from library", triggered=lambda: remove_from_library(anime)
        )
        remove_act.setEnabled(get_library().get(anime.mal_id) is not None)
        menu.addAction(remove_act)
        menu.addAction(
            Action(
                "Unfavorited" if anime.favorite else "Favorite",
                triggered=lambda: set_favorite(anime, not anime.favorite),
            )
        )
        if anime.url:
            menu.addSeparator()
            menu.addAction(
                Action(
                    "Open on MyAnimeList",
                    triggered=lambda: QDesktopServices.openUrl(QUrl(anime.url)),
                )
            )
        menu.exec(btn.mapToGlobal(btn.rect().center()))

    def _begin_selection_with(self, anime: Anime) -> None:
        if not self._selection_mode:
            self._enter_selection_mode()
        self._selected_ids.add(anime.mal_id)
        self._update_delete_button()
        self._populate_table(self._table_items)

    def _toggle_row_selection(self, anime: Anime) -> None:
        if anime.mal_id in self._selected_ids:
            self._selected_ids.discard(anime.mal_id)
        else:
            self._selected_ids.add(anime.mal_id)
        self._update_delete_button()
        self._populate_table(self._table_items)
