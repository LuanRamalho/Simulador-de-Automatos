import json
import math
import os
import tkinter as tk
from dataclasses import dataclass, asdict
from tkinter import filedialog, messagebox, simpledialog, ttk


EPSILON_ALIASES = {"ε", "eps", "epsilon", "e", ""}


@dataclass
class State:
    id: int
    name: str
    x: float
    y: float
    initial: bool = False
    final: bool = False


@dataclass
class Transition:
    id: int
    source: int
    target: int
    labels: list[str]


class AutomatonEditor:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Simulador de Autômatos")
        self.root.geometry("1200x800")
        self.root.minsize(1000, 700)

        self.state_radius = 30
        self.states: dict[int, State] = {}
        self.transitions: dict[int, Transition] = {}
        self.next_state_id = 1
        self.next_transition_id = 1

        self.mode = "select"
        self.selected_state_id: int | None = None
        self.drag_state_id: int | None = None
        self.drag_offset = (0, 0)
        self.connect_source_id: int | None = None
        self.selected_transition_id: int | None = None
        self.simulation_running = False
        self.animation_job = None
        self.simulation_frames: list[tuple[str | None, set[int], list[int]]] = []
        self.simulation_step = 0

        self._build_ui()
        self._bind_events()
        self._refresh_title()
        self._update_status("Pronto. Crie estados, conexões e simule uma cadeia.")

    def _build_ui(self):
        self._build_menu()

        top = ttk.Frame(self.root, padding=(10, 8, 10, 4))
        top.pack(side=tk.TOP, fill=tk.X)

        ttk.Label(top, text="Nome do autômato:").pack(side=tk.LEFT)
        self.automaton_name = tk.StringVar(value="Autômato 1")
        self.name_entry = ttk.Entry(top, textvariable=self.automaton_name, width=28)
        self.name_entry.pack(side=tk.LEFT, padx=(6, 16))
        self.name_entry.bind("<KeyRelease>", lambda e: (self._refresh_title(), self._refresh_info_panel()))

        self.mode_var = tk.StringVar(value="Modo: seleção")
        ttk.Label(top, textvariable=self.mode_var).pack(side=tk.LEFT, padx=(0, 16))

        ttk.Button(top, text="Adicionar estado", command=self.set_add_state_mode).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="Criar conexão", command=self.set_connect_mode).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="Selecionar", command=self.set_select_mode).pack(side=tk.LEFT, padx=4)
        ttk.Button(top, text="Limpar seleção", command=self.clear_selection).pack(side=tk.LEFT, padx=4)

        main = ttk.Frame(self.root)
        main.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        left = ttk.Frame(main, padding=(10, 8))
        left.pack(side=tk.LEFT, fill=tk.Y)

        ttk.Label(left, text="Controles do autômato", font=("Segoe UI", 11, "bold")).pack(anchor="w")

        self.info_text = tk.Text(left, width=36, height=22, wrap="word")
        self.info_text.pack(fill=tk.BOTH, expand=False, pady=(8, 10))
        self.info_text.configure(state="disabled")

        sim_box = ttk.LabelFrame(left, text="Simulação", padding=10)
        sim_box.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(sim_box, text="Entrada:").pack(anchor="w")
        self.input_var = tk.StringVar()
        self.input_entry = ttk.Entry(sim_box, textvariable=self.input_var)
        self.input_entry.pack(fill=tk.X, pady=(4, 8))
        ttk.Button(sim_box, text="Simular", command=self.start_simulation).pack(fill=tk.X)

        edit_box = ttk.LabelFrame(left, text="Edição", padding=10)
        edit_box.pack(fill=tk.X)
        ttk.Button(edit_box, text="Renomear estado selecionado", command=self.rename_selected_state).pack(fill=tk.X, pady=2)
        ttk.Button(edit_box, text="Excluir estado selecionado", command=self.delete_selected_state).pack(fill=tk.X, pady=2)
        ttk.Button(edit_box, text="Excluir conexão selecionada", command=self.delete_selected_transition).pack(fill=tk.X, pady=2)

        ttk.Label(
            left,
            text=(
                "Uso:\n"
                "• Adicionar estado: clique no canvas.\n"
                "• Criar conexão: clique na origem e depois no destino.\n"
                "• Botão direito sobre um estado: marca inicial/final.\n"
                "• Arrastar estado: clique e arraste.\n"
            ),
            justify="left",
        ).pack(anchor="w", pady=(12, 0))

        right = ttk.Frame(main, padding=(8, 8, 10, 8))
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.canvas = tk.Canvas(right, bg="#f8f9fb", highlightthickness=1, highlightbackground="#bfc7d5")
        self.canvas.pack(fill=tk.BOTH, expand=True)

        self.status_var = tk.StringVar(value="Pronto.")
        status = ttk.Label(self.root, textvariable=self.status_var, anchor="w", padding=(10, 5))
        status.pack(side=tk.BOTTOM, fill=tk.X)

    def _build_menu(self):
        menubar = tk.Menu(self.root)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="Salvar", command=self.save_automaton)
        file_menu.add_command(label="Ler", command=self.load_automaton)
        file_menu.add_separator()
        file_menu.add_command(label="Sair", command=self.root.quit)
        menubar.add_cascade(label="Arquivo", menu=file_menu)

        about_menu = tk.Menu(menubar, tearoff=0)
        about_menu.add_command(label="Sobre", command=self.show_about)
        menubar.add_cascade(label="Sobre", menu=about_menu)

        self.root.config(menu=menubar)

    def _bind_events(self):
        self.canvas.bind("<Button-1>", self.on_canvas_left_click)
        self.canvas.bind("<B1-Motion>", self.on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_canvas_left_release)
        self.canvas.bind("<Button-3>", self.on_canvas_right_click)
        self.canvas.bind("<Button-2>", self.on_canvas_right_click)

        self.root.bind("<Delete>", lambda e: self.delete_selected_state())
        self.root.bind("<Escape>", lambda e: self.cancel_current_action())
        self.canvas.bind("<Double-Button-1>", self.on_canvas_double_click)

    def _refresh_title(self):
        name = self.automaton_name.get().strip() or "Autômato"
        self.root.title(f"Simulador de Autômatos - {name}")

    def _update_status(self, text: str):
        self.status_var.set(text)
        self._refresh_info_panel()

    def _refresh_info_panel(self):
        lines = []
        lines.append(f"Autômato: {self.automaton_name.get().strip() or 'Sem nome'}")
        lines.append(f"Estados: {len(self.states)}")
        lines.append(f"Conexões: {len(self.transitions)}")
        initials = [s.name for s in self.states.values() if s.initial]
        finals = [s.name for s in self.states.values() if s.final]
        lines.append(f"Inicial: {', '.join(initials) if initials else 'não definido'}")
        lines.append(f"Finais: {', '.join(finals) if finals else 'não definidos'}")
        lines.append("")
        lines.append(f"Modo atual: {self.mode}")
        if self.selected_state_id and self.selected_state_id in self.states:
            st = self.states[self.selected_state_id]
            lines.append("")
            lines.append("Estado selecionado:")
            lines.append(f"  Nome: {st.name}")
            lines.append(f"  Posição: ({int(st.x)}, {int(st.y)})")
            lines.append(f"  Inicial: {'sim' if st.initial else 'não'}")
            lines.append(f"  Final: {'sim' if st.final else 'não'}")
        if self.selected_transition_id and self.selected_transition_id in self.transitions:
            tr = self.transitions[self.selected_transition_id]
            lines.append("")
            lines.append("Conexão selecionada:")
            lines.append(f"  {self.transition_label(tr)}")
        if self.connect_source_id and self.connect_source_id in self.states:
            lines.append("")
            lines.append(f"Conectando a partir de: {self.states[self.connect_source_id].name}")

        self.info_text.configure(state="normal")
        self.info_text.delete("1.0", tk.END)
        self.info_text.insert(tk.END, "\n".join(lines))
        self.info_text.configure(state="disabled")

    def set_select_mode(self):
        self.mode = "select"
        self.connect_source_id = None
        self.mode_var.set("Modo: seleção")
        self._update_status("Modo seleção ativado.")
        self.redraw()

    def set_add_state_mode(self):
        self.mode = "add_state"
        self.connect_source_id = None
        self.mode_var.set("Modo: adicionar estado")
        self._update_status("Clique em um ponto vazio do canvas para adicionar um estado.")
        self.redraw()

    def set_connect_mode(self):
        self.mode = "connect"
        self.connect_source_id = None
        self.mode_var.set("Modo: criar conexão")
        self._update_status("Clique no estado de origem e depois no estado de destino.")
        self.redraw()

    def cancel_current_action(self):
        self.connect_source_id = None
        if self.mode in {"add_state", "connect"}:
            self.set_select_mode()
        else:
            self.clear_selection()

    def clear_selection(self):
        self.selected_state_id = None
        self.selected_transition_id = None
        self.drag_state_id = None
        self.connect_source_id = None
        self._update_status("Seleção limpa.")
        self.redraw()

    def find_state_at(self, x: float, y: float) -> int | None:
        for sid, st in reversed(list(self.states.items())):
            if (st.x - x) ** 2 + (st.y - y) ** 2 <= self.state_radius ** 2:
                return sid
        return None

    def find_transition_at(self, x: float, y: float) -> int | None:
        # Best effort for selection: checks distance to edge segments/loops.
        threshold = 8.0
        for tid, tr in self.transitions.items():
            src = self.states.get(tr.source)
            dst = self.states.get(tr.target)
            if not src or not dst:
                continue
            if src.id == dst.id:
                # Self-loop approximate selection area above the node.
                cx, cy = src.x, src.y - self.state_radius - 15
                if abs(x - cx) <= 28 and abs(y - cy) <= 28:
                    return tid
            else:
                dist = self._point_to_segment_distance(x, y, src.x, src.y, dst.x, dst.y)
                if dist <= threshold:
                    return tid
        return None

    @staticmethod
    def _point_to_segment_distance(px, py, x1, y1, x2, y2) -> float:
        dx = x2 - x1
        dy = y2 - y1
        if dx == 0 and dy == 0:
            return math.hypot(px - x1, py - y1)
        t = ((px - x1) * dx + (py - y1) * dy) / float(dx * dx + dy * dy)
        t = max(0.0, min(1.0, t))
        proj_x = x1 + t * dx
        proj_y = y1 + t * dy
        return math.hypot(px - proj_x, py - proj_y)

    def on_canvas_left_click(self, event):
        if self.simulation_running:
            return

        sid = self.find_state_at(event.x, event.y)

        if self.mode == "add_state":
            if sid is None:
                self.create_state_at(event.x, event.y)
            else:
                self.selected_state_id = sid
                self._update_status("Clique em um ponto vazio para criar um novo estado, ou volte ao modo seleção.")
            return

        if self.mode == "connect":
            if sid is None:
                self._update_status("Clique em um estado para iniciar a conexão.")
                return
            if self.connect_source_id is None:
                self.connect_source_id = sid
                self.selected_state_id = sid
                self._update_status(f"Origem selecionada: {self.states[sid].name}. Escolha o destino.")
                self.redraw()
            else:
                source = self.connect_source_id
                target = sid
                self.connect_source_id = None
                self.create_transition(source, target)
            return

        if sid is not None:
            self.selected_state_id = sid
            self.selected_transition_id = None
            self.drag_state_id = sid
            st = self.states[sid]
            self.drag_offset = (event.x - st.x, event.y - st.y)
            self._update_status(f"Estado selecionado: {st.name}.")
        else:
            tid = self.find_transition_at(event.x, event.y)
            self.selected_state_id = None
            self.drag_state_id = None
            self.selected_transition_id = tid
            if tid is not None:
                self._update_status(f"Conexão selecionada: {self.transition_label(self.transitions[tid])}.")
            else:
                self._update_status("Canvas livre.")
        self.redraw()

    def on_canvas_drag(self, event):
        if self.simulation_running:
            return
        if self.drag_state_id is None:
            return
        st = self.states.get(self.drag_state_id)
        if not st:
            return
        st.x = event.x - self.drag_offset[0]
        st.y = event.y - self.drag_offset[1]
        self.redraw()

    def on_canvas_left_release(self, event):
        self.drag_state_id = None

    def on_canvas_double_click(self, event):
        if self.simulation_running:
            return
        sid = self.find_state_at(event.x, event.y)
        if sid is not None:
            self.selected_state_id = sid
            self.rename_state(sid)

    def on_canvas_right_click(self, event):
        if self.simulation_running:
            return
        sid = self.find_state_at(event.x, event.y)
        if sid is None:
            return
        self.selected_state_id = sid
        self.selected_transition_id = None
        self._show_state_menu(event)

    def _show_state_menu(self, event):
        menu = tk.Menu(self.root, tearoff=0)
        st = self.states[self.selected_state_id]
        if st.initial:
            menu.add_command(label="Remover inicial", command=lambda: self.toggle_initial(st.id, False))
        else:
            menu.add_command(label="Definir como inicial", command=lambda: self.toggle_initial(st.id, True))
        if st.final:
            menu.add_command(label="Remover final", command=lambda: self.toggle_final(st.id, False))
        else:
            menu.add_command(label="Definir como final", command=lambda: self.toggle_final(st.id, True))
        menu.add_separator()
        menu.add_command(label="Renomear", command=self.rename_selected_state)
        menu.add_command(label="Excluir", command=self.delete_selected_state)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def create_state_at(self, x: float, y: float):
        while True:
            name = simpledialog.askstring("Novo estado", "Digite o nome do estado:")
            if name is None:
                self._update_status("Criação de estado cancelada.")
                return
            name = name.strip()
            if not name:
                messagebox.showwarning("Nome inválido", "O nome do estado não pode ficar vazio.")
                continue
            if self.state_name_exists(name):
                messagebox.showwarning("Nome repetido", "Já existe um estado com esse nome. Escolha outro.")
                continue
            break

        state = State(id=self.next_state_id, name=name, x=x, y=y)
        self.states[state.id] = state
        self.next_state_id += 1
        self.selected_state_id = state.id
        self.selected_transition_id = None
        self.set_select_mode()
        self._update_status(f"Estado '{name}' criado.")
        self.redraw()

    def rename_selected_state(self):
        if self.selected_state_id not in self.states:
            messagebox.showinfo("Renomear", "Selecione um estado primeiro.")
            return
        self.rename_state(self.selected_state_id)

    def rename_state(self, sid: int):
        st = self.states.get(sid)
        if not st:
            return
        while True:
            new_name = simpledialog.askstring("Renomear estado", "Novo nome do estado:", initialvalue=st.name)
            if new_name is None:
                return
            new_name = new_name.strip()
            if not new_name:
                messagebox.showwarning("Nome inválido", "O nome do estado não pode ficar vazio.")
                continue
            if new_name != st.name and self.state_name_exists(new_name):
                messagebox.showwarning("Nome repetido", "Já existe um estado com esse nome. Escolha outro.")
                continue
            break
        st.name = new_name
        self._update_status(f"Estado renomeado para '{new_name}'.")
        self.redraw()

    def state_name_exists(self, name: str) -> bool:
        return any(s.name == name for s in self.states.values())

    def delete_selected_state(self):
        sid = self.selected_state_id
        if sid not in self.states:
            messagebox.showinfo("Excluir", "Selecione um estado primeiro.")
            return
        st = self.states[sid]
        if not messagebox.askyesno("Confirmar exclusão", f"Excluir o estado '{st.name}' e suas conexões?"):
            return
        to_delete = [tid for tid, tr in self.transitions.items() if tr.source == sid or tr.target == sid]
        for tid in to_delete:
            del self.transitions[tid]
        del self.states[sid]
        if self.connect_source_id == sid:
            self.connect_source_id = None
        self.selected_state_id = None
        self.selected_transition_id = None
        self.drag_state_id = None
        self._update_status(f"Estado '{st.name}' removido.")
        self.redraw()

    def delete_selected_transition(self):
        tid = self.selected_transition_id
        if tid not in self.transitions:
            messagebox.showinfo("Excluir conexão", "Selecione uma conexão primeiro.")
            return
        tr = self.transitions[tid]
        label = self.transition_label(tr)
        if not messagebox.askyesno("Confirmar exclusão", f"Excluir a conexão '{label}'?"):
            return
        del self.transitions[tid]
        self.selected_transition_id = None
        self._update_status(f"Conexão '{label}' removida.")
        self.redraw()

    def create_transition(self, source_id: int, target_id: int):
        if source_id not in self.states or target_id not in self.states:
            self._update_status("Não foi possível criar a conexão.")
            return
        src = self.states[source_id]
        dst = self.states[target_id]
        title = f"{src.name} → {dst.name}"
        raw = simpledialog.askstring(
            "Nova conexão",
            "Digite o símbolo ou os símbolos da transição.\n"
            "Use vírgula para múltiplos símbolos. Use ε para transição vazia.",
            initialvalue="a",
        )
        if raw is None:
            self._update_status("Criação de conexão cancelada.")
            return
        labels = self.parse_labels(raw)
        if not labels:
            messagebox.showwarning("Entrada inválida", "Digite ao menos um símbolo.")
            return
        tr = Transition(id=self.next_transition_id, source=source_id, target=target_id, labels=labels)
        self.transitions[tr.id] = tr
        self.next_transition_id += 1
        self._update_status(f"Conexão criada: {title} com rótulo {', '.join(labels)}.")
        self.set_select_mode()
        self.redraw()

    def parse_labels(self, raw: str) -> list[str]:
        labels = []
        for token in raw.replace(";", ",").split(","):
            t = token.strip()
            if not t:
                continue
            if t.lower() in {"epsilon", "eps"}:
                t = "ε"
            labels.append(t)
        # Remove duplicates but keep order
        seen = set()
        result = []
        for x in labels:
            if x not in seen:
                seen.add(x)
                result.append(x)
        return result

    def transition_label(self, tr: Transition) -> str:
        src = self.states.get(tr.source)
        dst = self.states.get(tr.target)
        src_name = src.name if src else "?"
        dst_name = dst.name if dst else "?"
        return f"{src_name} → {dst_name} [{', '.join(tr.labels)}]"

    def toggle_initial(self, sid: int, make_initial: bool):
        if sid not in self.states:
            return
        if make_initial:
            for st in self.states.values():
                st.initial = False
            self.states[sid].initial = True
            self._update_status(f"Estado '{self.states[sid].name}' definido como inicial.")
        else:
            self.states[sid].initial = False
            self._update_status(f"Estado '{self.states[sid].name}' deixou de ser inicial.")
        self.redraw()

    def toggle_final(self, sid: int, make_final: bool):
        if sid not in self.states:
            return
        self.states[sid].final = make_final
        action = "definido como final" if make_final else "removido dos finais"
        self._update_status(f"Estado '{self.states[sid].name}' {action}.")
        self.redraw()

    def save_automaton(self):
        path = filedialog.asksaveasfilename(
            title="Salvar autômato",
            defaultextension=".json",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        payload = {
            "name": self.automaton_name.get().strip(),
            "next_state_id": self.next_state_id,
            "next_transition_id": self.next_transition_id,
            "states": [asdict(s) for s in self.states.values()],
            "transitions": [asdict(t) for t in self.transitions.values()],
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            self._update_status(f"Autômato salvo em {os.path.basename(path)}.")
        except Exception as exc:
            messagebox.showerror("Erro ao salvar", str(exc))

    def load_automaton(self):
        path = filedialog.askopenfilename(
            title="Ler autômato",
            filetypes=[("JSON", "*.json")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
            self.clear_all(no_redraw=True)
            self.automaton_name.set(payload.get("name", "Autômato 1"))
            self.next_state_id = int(payload.get("next_state_id", 1))
            self.next_transition_id = int(payload.get("next_transition_id", 1))
            for s in payload.get("states", []):
                state = State(
                    id=int(s["id"]),
                    name=s["name"],
                    x=float(s["x"]),
                    y=float(s["y"]),
                    initial=bool(s.get("initial", False)),
                    final=bool(s.get("final", False)),
                )
                self.states[state.id] = state
            for t in payload.get("transitions", []):
                tr = Transition(
                    id=int(t["id"]),
                    source=int(t["source"]),
                    target=int(t["target"]),
                    labels=list(t.get("labels", [])),
                )
                self.transitions[tr.id] = tr
            self.selected_state_id = None
            self.connect_source_id = None
            self.mode = "select"
            self.mode_var.set("Modo: seleção")
            self._refresh_title()
            self._update_status(f"Autômato carregado de {os.path.basename(path)}.")
            self.redraw()
        except Exception as exc:
            messagebox.showerror("Erro ao ler", f"Não foi possível ler o arquivo.\n\n{exc}")

    def clear_all(self, no_redraw: bool = False):
        self.states.clear()
        self.transitions.clear()
        self.selected_state_id = None
        self.selected_transition_id = None
        self.connect_source_id = None
        self.drag_state_id = None
        self.next_state_id = 1
        self.next_transition_id = 1
        self.cancel_animation()
        if not no_redraw:
            self.redraw()

    def show_about(self):
        text = (
            "Simulador de Autômatos\n\n"
            "Este programa permite criar estados, nomear cada estado, "
            "criar conexões com símbolos, marcar estado inicial e finais, "
            "salvar e carregar o projeto em JSON e simular uma entrada com animação.\n\n"
            "Recursos principais:\n"
            "• Janela 1200x800 e redimensionável.\n"
            "• Criação visual de estados e transições.\n"
            "• Marcação de estado inicial e final via botão direito.\n"
            "• Edição por arrastar, renomear e excluir.\n"
            "• Simulação animada com destaque dos estados ativos.\n"
            "• Salvamento e leitura do autômato.\n\n"
            "Observação:\n"
            "O simulador trabalha como um autômato finito com suporte a múltiplas transições "
            "e transições vazias com ε."
        )
        messagebox.showinfo("Sobre o programa", text)

    def redraw(self):
        self.canvas.delete("all")
        self.draw_grid()
        self.draw_transitions()
        self.draw_states()
        self._refresh_info_panel()

    def draw_grid(self):
        w = max(self.canvas.winfo_width(), 1)
        h = max(self.canvas.winfo_height(), 1)
        step = 40
        for x in range(0, w, step):
            self.canvas.create_line(x, 0, x, h, fill="#eef1f5")
        for y in range(0, h, step):
            self.canvas.create_line(0, y, w, y, fill="#eef1f5")

    def draw_states(self):
        sim_active = set()
        sim_transition_ids = set()
        if self.simulation_running and self.simulation_frames:
            _, sim_active, sim_transition_ids = self.simulation_frames[min(self.simulation_step, len(self.simulation_frames) - 1)]

        for sid, st in self.states.items():
            fill = "#ffffff"
            outline = "#2b2f33"
            width = 2
            if sid == self.selected_state_id:
                outline = "#2f80ed"
                width = 3
            if sid in sim_active:
                fill = "#ffeaa7"
                outline = "#d35400"
                width = 3
            self.canvas.create_oval(
                st.x - self.state_radius,
                st.y - self.state_radius,
                st.x + self.state_radius,
                st.y + self.state_radius,
                fill=fill,
                outline=outline,
                width=width,
            )
            if st.initial:
                self.canvas.create_line(
                    st.x - self.state_radius - 40,
                    st.y,
                    st.x - self.state_radius - 8,
                    st.y,
                    arrow=tk.LAST,
                    width=2,
                    fill="#1f7a1f",
                )
            if st.final:
                self.canvas.create_oval(
                    st.x - self.state_radius + 6,
                    st.y - self.state_radius + 6,
                    st.x + self.state_radius - 6,
                    st.y + self.state_radius - 6,
                    outline="#8e44ad",
                    width=2,
                )
            self.canvas.create_text(
                st.x,
                st.y,
                text=st.name,
                font=("Segoe UI", 12, "bold"),
                fill="#1d1d1d",
            )

    def draw_transitions(self):
        pair_map = {}
        for tr in self.transitions.values():
            pair_map.setdefault((tr.source, tr.target), []).append(tr.id)

        for tid, tr in self.transitions.items():
            src = self.states.get(tr.source)
            dst = self.states.get(tr.target)
            if not src or not dst:
                continue
            is_active = self.simulation_running and self.simulation_frames and tid in self.simulation_frames[min(self.simulation_step, len(self.simulation_frames)-1)][2]
            is_selected = tid == self.selected_transition_id
            color = "#d35400" if is_active else ("#2f80ed" if is_selected else "#4a4f55")
            width = 4 if is_active or is_selected else 2

            if src.id == dst.id:
                self.draw_self_loop(src, tr, color, width)
            else:
                siblings = pair_map[(tr.source, tr.target)]
                idx = siblings.index(tr.id)
                count = len(siblings)
                offset = (idx - (count - 1) / 2) * 18
                self.draw_curved_transition(src, dst, tr, offset, color, width)

    def draw_curved_transition(self, src: State, dst: State, tr: Transition, offset: float, color: str, width: int):
        x1, y1, x2, y2 = self._intersect_points(src, dst)
        mx = (x1 + x2) / 2
        my = (y1 + y2) / 2
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy) or 1.0
        nx = -dy / length
        ny = dx / length
        cx = mx + nx * offset
        cy = my + ny * offset

        self.canvas.create_line(
            x1, y1, cx, cy, x2, y2,
            smooth=True,
            splinesteps=32,
            arrow=tk.LAST,
            fill=color,
            width=width,
        )

        label_x = (x1 + 2 * cx + x2) / 4
        label_y = (y1 + 2 * cy + y2) / 4
        self._draw_label_box(label_x, label_y, ", ".join(tr.labels))

    def draw_self_loop(self, st: State, tr: Transition, color: str, width: int):
        r = self.state_radius
        x = st.x
        y = st.y
        x1 = x - r + 2
        y1 = y - r - 45
        x2 = x + r - 2
        y2 = y - r - 5
        self.canvas.create_arc(
            x1, y1, x2, y2,
            start=30, extent=300,
            style=tk.ARC,
            outline=color,
            width=width,
        )
        self.canvas.create_line(x + 5, y - r - 5, x + 19, y - r - 4, arrow=tk.LAST, fill=color, width=width)
        self._draw_label_box(x, y - r - 55, ", ".join(tr.labels))

    def _draw_label_box(self, x, y, text):
        pad_x, pad_y = 6, 3
        tmp = self.canvas.create_text(x, y, text=text, font=("Segoe UI", 10, "bold"), fill="#111", tags=("temp_label",))
        bbox = self.canvas.bbox(tmp)
        if bbox:
            x1, y1, x2, y2 = bbox
            self.canvas.delete(tmp)
            self.canvas.create_rectangle(x1 - pad_x, y1 - pad_y, x2 + pad_x, y2 + pad_y, fill="#fffdf2", outline="#d0d4dc")
            self.canvas.create_text(x, y, text=text, font=("Segoe UI", 10, "bold"), fill="#111")

    def _intersect_points(self, src: State, dst: State):
        dx = dst.x - src.x
        dy = dst.y - src.y
        dist = math.hypot(dx, dy) or 1.0
        ux = dx / dist
        uy = dy / dist
        x1 = src.x + ux * self.state_radius
        y1 = src.y + uy * self.state_radius
        x2 = dst.x - ux * self.state_radius
        y2 = dst.y - uy * self.state_radius
        return x1, y1, x2, y2

    def epsilon_closure(self, states: set[int]):
        closure = set(states)
        used_transitions: list[int] = []
        stack = list(states)
        while stack:
            sid = stack.pop()
            for tr in self.transitions.values():
                if tr.source != sid:
                    continue
                if not any(lbl in EPSILON_ALIASES for lbl in tr.labels):
                    continue
                if tr.target not in closure:
                    closure.add(tr.target)
                    stack.append(tr.target)
                used_transitions.append(tr.id)
        return closure, used_transitions

    def start_simulation(self):
        if self.simulation_running:
            return
        if not self.states:
            messagebox.showwarning("Simulação", "Crie estados antes de simular.")
            return
        initials = [s.id for s in self.states.values() if s.initial]
        if not initials:
            messagebox.showwarning("Simulação", "Defina ao menos um estado inicial.")
            return

        raw_input_text = self.input_var.get()
        if raw_input_text is None:
            raw_input_text = ""
        input_text = raw_input_text.strip()
        # No restriction: empty input is allowed.
        self.simulation_frames = self.build_simulation_frames(input_text)
        self.simulation_step = 0
        self.simulation_running = True
        self.mode_var.set("Modo: simulação")
        self._update_status("Simulação iniciada.")
        self._animate_next_frame(input_text)

    def build_simulation_frames(self, input_text: str):
        frames: list[tuple[str | None, set[int], list[int]]] = []
        initials = {s.id for s in self.states.values() if s.initial}
        current, eps_used = self.epsilon_closure(initials)
        frames.append(("ε", set(current), eps_used))

        for ch in input_text:
            used = []
            next_states = set()
            for sid in current:
                for tr in self.transitions.values():
                    if tr.source != sid:
                        continue
                    if ch in tr.labels:
                        used.append(tr.id)
                        next_states.add(tr.target)
            current, eps_used = self.epsilon_closure(next_states)
            frames.append((ch, set(next_states), used))
            if eps_used:
                frames.append(("ε", set(current), eps_used))
        return frames

    def _animate_next_frame(self, input_text: str):
        if self.simulation_step >= len(self.simulation_frames):
            self.finish_simulation(input_text)
            return
        self.redraw()
        self.animation_job = self.root.after(900, self.advance_simulation, input_text)

    def advance_simulation(self, input_text: str):
        self.simulation_step += 1
        if self.simulation_step >= len(self.simulation_frames):
            self.finish_simulation(input_text)
            return
        self.redraw()
        self._animate_next_frame(input_text)

    def finish_simulation(self, input_text: str):
        self.simulation_running = False
        self.animation_job = None
        if not self.states:
            return
        _, active, _ = self.simulation_frames[-1] if self.simulation_frames else (None, set(), [])
        accepted = any(self.states[sid].final for sid in active if sid in self.states)
        if accepted:
            messagebox.showinfo("Resultado", f"A cadeia '{input_text}' foi ACEITA.")
            self._update_status(f"Cadeia '{input_text}' aceita.")
        else:
            messagebox.showinfo("Resultado", f"A cadeia '{input_text}' foi REJEITADA.")
            self._update_status(f"Cadeia '{input_text}' rejeitada.")
        self.redraw()

    def cancel_animation(self):
        self.simulation_running = False
        if self.animation_job is not None:
            try:
                self.root.after_cancel(self.animation_job)
            except Exception:
                pass
        self.animation_job = None
        self.simulation_frames = []
        self.simulation_step = 0

    def run(self):
        self.redraw()


def main():
    root = tk.Tk()
    try:
        ttk.Style().theme_use("clam")
    except Exception:
        pass
    app = AutomatonEditor(root)
    root.after(100, app.redraw)
    root.mainloop()


if __name__ == "__main__":
    main()
