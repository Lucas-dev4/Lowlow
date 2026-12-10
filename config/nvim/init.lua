-- =============================================================================
-- init.lua — Neovim do RICE // minimal (Neovim 0.12 ou mais novo)
-- Arquivo único, sem distro. Os plugins vêm pelo vim.pack, o gerenciador que já
-- vem no Neovim: só pywal.nvim (cores do wallpaper) e which-key (mapa de atalhos).
-- Na primeira abertura baixa os dois e já carrega, sem precisar fechar e reabrir.
-- Foco: C/C++ e Assembly (NASM x86-64 e ARM), mas serve para qualquer linguagem.
--
-- Esqueceu um atalho? F1 mostra todos. No modo normal, Espaço abre o menu.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Opções gerais
-- -----------------------------------------------------------------------------
local opt = vim.opt

opt.number = true             -- número das linhas
opt.relativenumber = false    -- números fixos
opt.cursorline = true         -- destaca a linha do cursor
opt.signcolumn = "yes"        -- coluna lateral fixa: o texto não "pula"
opt.scrolloff = 6             -- mantém linhas visíveis acima/abaixo do cursor
opt.wrap = false              -- código longo não quebra a linha
opt.mouse = "a"               -- mouse em todos os modos
opt.termguicolors = true      -- cores de 24 bits (necessário para o pywal)
opt.shortmess:append("I")     -- sem tela de boas-vindas
opt.showmode = false          -- o modo já aparece na barra de baixo
opt.laststatus = 3            -- uma barra só, embaixo de todas as janelas
opt.undofile = true           -- desfazer continua funcionando depois de fechar
opt.swapfile = false          -- o autosave já protege o trabalho
opt.updatetime = 300
opt.ignorecase = true         -- busca sem diferenciar maiúsculas...
opt.smartcase = true          -- ...a não ser que você digite uma maiúscula
opt.splitright = true
opt.splitbelow = true

-- Espaço é a tecla do menu (modo normal). Precisa vir antes de qualquer atalho.
vim.g.mapleader = " "

-- Indentação com TAB real, a convenção mais comum em C e Assembly.
opt.expandtab = false
opt.tabstop = 4
opt.shiftwidth = 4
opt.softtabstop = 0
opt.smartindent = true

-- TABs e espaços ficam invisíveis (sem → e ·). Para ver o que :Org vai mudar: :set list
opt.list = false
opt.listchars = { tab = "→ ", trail = "·", nbsp = "␣" }

-- -----------------------------------------------------------------------------
-- 2. Tipos de arquivo: Assembly
-- -----------------------------------------------------------------------------
-- .asm/.nasm usam a sintaxe NASM (x86-64). .s/.S ficam como GAS, que cobre ARM.
vim.filetype.add({
	extension = { asm = "nasm", nasm = "nasm", s = "asm", S = "asm" },
})

-- Comentários corretos para "gc" (comentar linhas), nativo do Neovim.
vim.api.nvim_create_autocmd("FileType", {
	pattern = { "nasm" },
	callback = function() vim.bo.commentstring = "; %s" end,
})
vim.api.nvim_create_autocmd("FileType", {
	pattern = { "asm" },
	callback = function() vim.bo.commentstring = "// %s" end,
})

-- -----------------------------------------------------------------------------
-- 3. Plugins pelo vim.pack (instala e carrega na mesma abertura)
-- -----------------------------------------------------------------------------
-- O vim.pack.add espera o download terminar antes de seguir, então o resto do
-- arquivo já encontra os plugins. As versões ficam em nvim-pack-lock.json, ao
-- lado deste arquivo. Para atualizar: :LwUpdate (mostra o que muda; :w confirma).
-- Sem internet (ou sem git), abre com o tema embutido e sem o mapa de atalhos.
if vim.pack then
	local ok, err = pcall(vim.pack.add, {
		"https://github.com/AlphaTechnolog/pywal.nvim",
		{ src = "https://github.com/folke/which-key.nvim", version = vim.version.range("3") },
	}, { confirm = false })   -- confirm = false: não pergunta antes de instalar
	if not ok then
		vim.notify("Não consegui instalar os plugins (precisa de git e internet):\n" .. tostring(err), vim.log.levels.WARN)
	end
	vim.api.nvim_create_user_command("LwUpdate", function() vim.pack.update() end,
		{ desc = "Procura atualizações dos plugins" })
	-- Nome antigo: ainda funciona, mas avisa do novo.
	vim.api.nvim_create_user_command("RiceUpdate", function()
		vim.notify(":RiceUpdate agora é :LwUpdate", vim.log.levels.WARN)
		vim.pack.update()
	end, { desc = "Nome antigo de :LwUpdate" })
else
	vim.notify("Este init.lua pede o Neovim 0.12 ou mais novo (vim.pack)", vim.log.levels.WARN)
end

-- Carrega um plugin se ele estiver instalado; sem ele, devolve nil.
local function plugin(name)
	local ok, mod = pcall(require, name)
	return ok and mod or nil
end

-- -----------------------------------------------------------------------------
-- 4. Tema: cores do wallpaper + fundo transparente
-- -----------------------------------------------------------------------------
-- O rice escreve as cores do terminal neste arquivo a cada troca de wallpaper.
local wal_file = vim.fn.expand("~/.cache/wal/colors-wal.vim")

-- Tira o fundo dos grupos principais: aparece o fundo do Kitty atrás.
local function transparent()
	for _, group in ipairs({
		"Normal", "NormalNC", "NormalFloat", "FloatBorder", "FloatTitle",
		"SignColumn", "LineNr", "CursorLineNr", "FoldColumn", "EndOfBuffer",
		"StatusLine", "StatusLineNC", "MsgArea", "WinSeparator", "TabLine", "TabLineFill", "WinBar", "WinBarNC",
	}) do
		local hl = vim.api.nvim_get_hl(0, { name = group, link = false })
		hl.bg = nil
		hl.ctermbg = nil
		vim.api.nvim_set_hl(0, group, hl)
	end
end

-- Barra de baixo, sem plugin: modo, branch, arquivo, avisos, TAB/SPC, tipo e posição.
-- A cor do modo vem do pywal (ou do tema embutido); o fundo é transparente.
local mode_names = {
	n = { "NORMAL", "RiceModeNormal" }, i = { "INSERT", "RiceModeInsert" },
	v = { "VISUAL", "RiceModeVisual" }, V = { "V-LINE", "RiceModeVisual" }, ["\22"] = { "V-BLOCK", "RiceModeVisual" },
	s = { "SELECT", "RiceModeVisual" }, S = { "S-LINE", "RiceModeVisual" },
	R = { "REPLACE", "RiceModeReplace" }, c = { "COMMAND", "RiceModeCommand" }, t = { "TERMINAL", "RiceModeInsert" },
}

local function statusline_colors(c)
	local groups = {
		RiceModeNormal = c and c.color4, RiceModeInsert = c and c.color2, RiceModeVisual = c and c.color6,
		RiceModeReplace = c and c.color1, RiceModeCommand = c and c.color5,
	}
	local fallback = { RiceModeNormal = "Function", RiceModeInsert = "String", RiceModeVisual = "Special",
		RiceModeReplace = "Error", RiceModeCommand = "Constant" }
	for group, color in pairs(groups) do
		if color then
			vim.api.nvim_set_hl(0, group, { fg = color, bold = true })
		else
			vim.api.nvim_set_hl(0, group, { link = fallback[group] })
		end
	end
end

-- A branch do git de cada arquivo, lida uma vez ao abrir (sem travar a digitação).
vim.api.nvim_create_autocmd({ "BufEnter", "FocusGained" }, {
	callback = function(args)
		local name = vim.api.nvim_buf_get_name(args.buf)
		if name == "" or vim.bo[args.buf].buftype ~= "" or vim.fn.executable("git") == 0 then return end
		vim.system({ "git", "-C", vim.fn.fnamemodify(name, ":h"), "branch", "--show-current" }, { text = true },
			vim.schedule_wrap(function(out)
				if vim.api.nvim_buf_is_valid(args.buf) then
					vim.b[args.buf].rice_branch = out.code == 0 and vim.trim(out.stdout) or nil
					vim.cmd.redrawstatus()
				end
			end))
	end,
})

-- Modo PLACA: a pasta do projeto PlatformIO (ESP32, Arduino...) deste arquivo, ou nil.
-- O arquivo decide: um .py dentro do projeto continua rodando como Python.
local board_types = { c = true, cpp = true, arduino = true }
local function board_root(file, buf)
	if file:match("^%w+://") then return nil end
	if not board_types[vim.bo[buf].filetype] and vim.fs.basename(file) ~= "platformio.ini" then return nil end
	return vim.fs.root(file, "platformio.ini")
end

-- Portas USB das placas ligadas agora (CP210x/CH340 viram ttyUSB; USB nativo, ttyACM).
local function board_ports()
	local ports = vim.fn.glob("/dev/ttyUSB*", true, true)
	return vim.list_extend(ports, vim.fn.glob("/dev/ttyACM*", true, true))
end

vim.api.nvim_create_autocmd({ "BufEnter", "FileType" }, {
	callback = function(args)
		local name = vim.api.nvim_buf_get_name(args.buf)
		if name ~= "" and vim.bo[args.buf].buftype == "" then
			vim.b[args.buf].rice_board = board_root(name, args.buf)
		end
	end,
})

function _G.rice_statusline()
	local mode = mode_names[vim.fn.mode():sub(1, 1)] or { vim.fn.mode(), "RiceModeNormal" }
	local parts = { "%#" .. mode[2] .. "# " .. mode[1] .. " %*" }
	if vim.b.rice_branch and vim.b.rice_branch ~= "" then table.insert(parts, " " .. vim.b.rice_branch .. " |") end
	if vim.b.rice_board then
		table.insert(parts, " PLACA " .. vim.fn.fnamemodify(board_ports()[1] or "sem USB", ":t") .. " |")
	end
	table.insert(parts, " %f%m%r %=")
	local count = vim.diagnostic.count(0)
	local errors, warns = count[vim.diagnostic.severity.ERROR] or 0, count[vim.diagnostic.severity.WARN] or 0
	if errors > 0 then table.insert(parts, "%#DiagnosticError#E" .. errors .. "%* ") end
	if warns > 0 then table.insert(parts, "%#DiagnosticWarn#W" .. warns .. "%* ") end
	-- Mostra se o buffer indenta com TAB ou espaços.
	table.insert(parts, (vim.bo.expandtab and "SPC" or "TAB") .. " | " .. (vim.bo.filetype ~= "" and vim.bo.filetype or "-"))
	table.insert(parts, " | %p%% | %l:%c ")
	return table.concat(parts)
end
opt.statusline = "%!v:lua.rice_statusline()"

-- O pywal.nvim pinta comentários, setas de TAB e o número da linha com a color1.
-- No rice a color1 é o vermelho de erro, então esses grupos vão para tons calmos.
local function calm(c)
	for _, group in ipairs({ "Comment", "@comment", "TSComment" }) do
		vim.api.nvim_set_hl(0, group, { fg = c.color8, italic = true })
	end
	vim.api.nvim_set_hl(0, "Whitespace", { fg = c.color8 })
	vim.api.nvim_set_hl(0, "NonText", { fg = c.color8 })
	vim.api.nvim_set_hl(0, "LineNr", { fg = c.color8 })
	vim.api.nvim_set_hl(0, "CursorLineNr", { fg = c.color4, bold = true })
end

local function apply_theme()
	local pywal, core = plugin("pywal"), plugin("pywal.core")
	if pywal and core and vim.fn.filereadable(wal_file) == 1 then
		pywal.setup()
		local colors = core.get_colors()
		calm(colors)
		statusline_colors(colors)
	else
		-- Sem o arquivo do rice (ou sem o plugin), usa um tema embutido em vez de quebrar.
		vim.cmd.colorscheme("habamax")
		statusline_colors(nil)
	end
	transparent()
end

apply_theme()

-- Recarrega as cores na hora em que o rice reescreve o arquivo.
-- Observa a pasta, porque o arquivo é trocado de forma atômica (rename).
local watcher = vim.uv.new_fs_event()
if watcher and vim.fn.isdirectory(vim.fn.fnamemodify(wal_file, ":h")) == 1 then
	watcher:start(vim.fn.fnamemodify(wal_file, ":h"), {}, function(_, name)
		if name == "colors-wal.vim" then
			vim.schedule(apply_theme)
		end
	end)
end
vim.api.nvim_create_user_command("RiceTheme", apply_theme, { desc = "Recarrega as cores do wallpaper" })

-- -----------------------------------------------------------------------------
-- 5. Autosave
-- -----------------------------------------------------------------------------
-- Salva ao sair do modo inserção, ao trocar de buffer ou de janela, depois de
-- qualquer edição no modo normal e 300 ms depois de parar de digitar (sem sair do insert).
-- Salva só arquivos reais, com nome, alterados e graváveis.
local function autosave(buf)
	local bo = vim.bo[buf]
	if bo.modified and bo.buftype == "" and bo.modifiable and not bo.readonly
		and vim.api.nvim_buf_get_name(buf) ~= "" then
		vim.api.nvim_buf_call(buf, function() vim.cmd("silent! lockmarks update") end)
	end
end

local autosave_group = vim.api.nvim_create_augroup("RiceAutosave", { clear = true })
vim.api.nvim_create_autocmd({ "InsertLeave", "BufLeave", "FocusLost", "TextChanged" }, {
	group = autosave_group,
	callback = function(args) autosave(args.buf) end,
})

-- Enquanto digita: cada tecla reinicia a contagem; 300 ms sem digitar, salva.
local typing = vim.uv.new_timer()
vim.api.nvim_create_autocmd("TextChangedI", {
	group = autosave_group,
	callback = function(args)
		typing:stop()
		typing:start(300, 0, vim.schedule_wrap(function()
			if vim.api.nvim_buf_is_valid(args.buf) then autosave(args.buf) end
		end))
	end,
})

-- -----------------------------------------------------------------------------
-- 5b. Modo inserção ao entrar
-- -----------------------------------------------------------------------------
-- Abrir o Neovim, um arquivo ou voltar para uma janela editável já entra no insert.
-- Janelas especiais (saída, ajuda, mapa de atalhos) ficam no modo normal.
vim.api.nvim_create_autocmd({ "VimEnter", "BufEnter", "WinEnter" }, {
	callback = function(args)
		local bo = vim.bo[args.buf]
		if bo.buftype == "" and bo.modifiable and not bo.readonly then
			vim.cmd.startinsert()
		elseif bo.buftype ~= "" then
			vim.cmd.stopinsert()  -- saída, ajuda e afins não recebem digitação
		end
	end,
})

-- -----------------------------------------------------------------------------
-- 6. :Org — reindenta o arquivo inteiro com TAB real
-- -----------------------------------------------------------------------------
-- Converte a indentação de cada linha para TABs.
-- Com regra de indentação, sobras de espaço são alinhamento (ex.: argumentos) e ficam.
-- Sem regra, cada nível vira um TAB, arredondando sobras como "  mov".
local function tabify_leading_whitespace(keep_alignment)
	local ts = vim.bo.tabstop
	for lnum = 1, vim.api.nvim_buf_line_count(0) do
		local line = vim.api.nvim_buf_get_lines(0, lnum - 1, lnum, false)[1]
		local lead = line:match("^[ \t]*")
		if lead ~= "" and line ~= lead then
			local width = vim.fn.indent(lnum)
			local new
			if keep_alignment then
				new = string.rep("\t", math.floor(width / ts)) .. string.rep(" ", width % ts)
			else
				new = string.rep("\t", math.max(1, math.floor((width + ts / 2) / ts)))
			end
			if new ~= lead then
				vim.api.nvim_buf_set_lines(0, lnum - 1, lnum, false, { new .. line:sub(#lead + 1) })
			end
		end
	end
end

vim.api.nvim_create_user_command("Org", function()
	local view = vim.fn.winsaveview()
	vim.bo.expandtab = false
	-- Só reindenta quando a linguagem tem regra de indentação (C/C++ têm).
	-- Assembly não tem: lá, reindentar empurraria os rótulos; só troca os espaços por TAB.
	local has_rules = vim.bo.indentexpr ~= "" or vim.bo.cindent or vim.bo.lisp
	if has_rules then
		vim.cmd("silent keepjumps normal! gg=G")
	end
	tabify_leading_whitespace(has_rules)
	vim.fn.winrestview(view)
	vim.notify(has_rules and "Org: reindentado com TAB" or "Org: indentação convertida para TAB (sem regra de indentação)")
end, { desc = "Reindenta o arquivo inteiro com TAB real" })

-- -----------------------------------------------------------------------------
-- 7. Atalhos estilo VSCode
-- -----------------------------------------------------------------------------
local map = vim.keymap.set

-- Ctrl+A: selecionar tudo.
map("n", "<C-a>", "ggVG", { desc = "Selecionar tudo" })
map({ "i", "x" }, "<C-a>", "<Esc>ggVG", { desc = "Selecionar tudo" })

-- Ctrl+C / Ctrl+X: sem seleção, agem na linha inteira (como no VSCode).
map("x", "<C-c>", '"+ygv', { desc = "Copiar seleção" })
map("n", "<C-c>", '"+yy', { desc = "Copiar linha" })
map("i", "<C-c>", '<Cmd>normal! "+yy<CR>', { desc = "Copiar linha" })
map("x", "<C-x>", '"+d', { desc = "Recortar seleção" })
map("n", "<C-x>", '"+dd', { desc = "Recortar linha" })
map("i", "<C-x>", '<Cmd>normal! "+dd<CR>', { desc = "Recortar linha" })

-- Ctrl+V: cola do clipboard do sistema; no modo inserção continua inserindo.
map("n", "<C-v>", '"+P', { desc = "Colar" })
map("x", "<C-v>", '"+P', { desc = "Colar sobre a seleção" })
map("i", "<C-v>", "<C-r><C-o>+", { desc = "Colar" })

-- Ctrl+Z / Ctrl+Y: desfazer e refazer.
map("n", "<C-z>", "u", { desc = "Desfazer" })
map("i", "<C-z>", "<Cmd>undo<CR>", { desc = "Desfazer" })
map("x", "<C-z>", "<Esc>u", { desc = "Desfazer" })
map("n", "<C-y>", "<C-r>", { desc = "Refazer" })
map("i", "<C-y>", "<Cmd>redo<CR>", { desc = "Refazer" })
map("x", "<C-y>", "<Esc><C-r>", { desc = "Refazer" })

-- Ctrl+S salva, Ctrl+Q sai (pergunta se algo não foi salvo).
map({ "n", "i", "x" }, "<C-s>", "<Cmd>update<CR>", { desc = "Salvar" })
map({ "n", "i", "x" }, "<C-q>", "<Cmd>confirm qa<CR>", { desc = "Sair" })

-- Ctrl+/: comenta ou descomenta a linha (ou a seleção) com o gc nativo, que usa o
-- comentário do tipo de arquivo (// em C, ; em NASM). O terminal pode mandar Ctrl+/
-- como <C-/> (protocolo de teclado do Kitty) ou como <C-_> (terminais antigos).
local function comment_line()
	local row, col = unpack(vim.api.nvim_win_get_cursor(0))
	local before = #vim.api.nvim_get_current_line()
	vim.cmd("normal gcc")
	-- O cursor acompanha o texto que andou para a direita ou para a esquerda.
	local shift = #vim.api.nvim_get_current_line() - before
	vim.api.nvim_win_set_cursor(0, { row, math.max(0, col + shift) })
end
for _, key in ipairs({ "<C-/>", "<C-_>" }) do
	map("n", key, comment_line, { desc = "Comentar linha" })
	map("i", key, comment_line, { desc = "Comentar linha" })
	map("x", key, "gcgv", { remap = true, desc = "Comentar seleção" })
end

-- o volta para o modo inserção sem criar linha nova (no Vim puro, o abre uma linha
-- abaixo). Depois de uma seleção (Ctrl+A) volta para onde você estava digitando.
map("n", "o", "i", { desc = "Voltar para a inserção" })
map("x", "o", "<Esc>gi", { desc = "Sair da seleção e voltar para onde digitava" })

-- Alt+↑ / Alt+↓: move a linha (ou a seleção) sem mexer na indentação,
-- para não deslocar rótulos de Assembly. Use :Org para arrumar depois.
local function move_line(dir)
	local lnum = vim.fn.line(".")
	if (dir > 0 and lnum == vim.fn.line("$")) or (dir < 0 and lnum == 1) then
		return
	end
	local col = vim.api.nvim_win_get_cursor(0)[2]
	vim.cmd(dir > 0 and "silent move .+1" or "silent move .-2")
	vim.api.nvim_win_set_cursor(0, { vim.fn.line("."), col })
end

map("x", "<A-Down>", ":<C-u>silent! '<,'>move '>+1<CR>gv", { desc = "Mover seleção para baixo", silent = true })
map("x", "<A-Up>", ":<C-u>silent! '<,'>move '<-2<CR>gv", { desc = "Mover seleção para cima", silent = true })

-- Shift+setas: seleção. Para cima/baixo seleciona linhas inteiras.
-- No modo inserção, <C-o> abre a seleção e o Esc volta para o insert.
map("n", "<S-Up>", "Vk", { desc = "Selecionar linha acima" })
map("n", "<S-Down>", "Vj", { desc = "Selecionar linha abaixo" })
map("n", "<S-Left>", "vh", { desc = "Selecionar à esquerda" })
map("n", "<S-Right>", "vl", { desc = "Selecionar à direita" })
map("i", "<S-Up>", "<C-o>Vk", { desc = "Selecionar linha acima" })
map("i", "<S-Down>", "<C-o>Vj", { desc = "Selecionar linha abaixo" })
map("i", "<S-Left>", "<C-o>vh", { desc = "Selecionar à esquerda" })
map("i", "<S-Right>", "<C-o>vl", { desc = "Selecionar à direita" })
-- Seta sem Shift cancela a seleção e anda, como em qualquer editor. Se a seleção
-- começou no insert, o Esc volta direto para a digitação.
for _, arrow in ipairs({ "<Up>", "<Down>", "<Left>", "<Right>" }) do
	map("x", arrow, "<Esc>" .. arrow, { desc = "Cancelar seleção e mover" })
end
map("x", "<S-Up>", "k", { desc = "Estender seleção para cima" })
map("x", "<S-Down>", "j", { desc = "Estender seleção para baixo" })
map("x", "<S-Left>", "h", { desc = "Estender seleção à esquerda" })
map("x", "<S-Right>", "l", { desc = "Estender seleção à direita" })

-- -----------------------------------------------------------------------------
-- 8. Pares automáticos: ( [ { ' "
-- -----------------------------------------------------------------------------
local closing = { ["("] = ")", ["["] = "]", ["{"] = "}", ['"'] = '"', ["'"] = "'" }

-- Caracteres antes e depois do cursor.
local function around()
	local col = vim.api.nvim_win_get_cursor(0)[2]
	local line = vim.api.nvim_get_current_line()
	return line:sub(col, col), line:sub(col + 1, col + 1)
end

-- <C-g>U mantém o desfazer e o "." funcionando depois de mover o cursor.
local right, left = "<C-g>U<Right>", "<C-g>U<Left>"

for open, close in pairs(closing) do
	map("i", open, function()
		local before, after = around()
		if open == close then
			if after == close then return right end      -- pula a aspa que já fecha
			if before:match("[%w]") then return open end  -- it's, don't: só um apóstrofo
		end
		if after:match("[%w]") then return open end      -- antes de uma palavra, não fecha
		return open .. close .. left
	end, { expr = true, desc = "Par automático " .. open .. close })
end

-- Digitar o fechamento quando ele já está à direita só passa por cima.
for _, close in ipairs({ ")", "]", "}" }) do
	map("i", close, function()
		local _, after = around()
		return after == close and right or close
	end, { expr = true })
end

-- Backspace entre um par vazio apaga os dois.
map("i", "<BS>", function()
	local before, after = around()
	return closing[before] == after and after ~= "" and "<BS><Del>" or "<BS>"
end, { expr = true })

-- Enter entre { } abre um bloco com a linha do meio já indentada.
map("i", "<CR>", function()
	local before, after = around()
	return (before == "{" and after == "}") and "<CR><Esc>O" or "<CR>"
end, { expr = true })

-- -----------------------------------------------------------------------------
-- 9. Ctrl+R: compila e roda o arquivo, saída num painel à direita
-- -----------------------------------------------------------------------------
-- Não é um terminal: o teclado do programa vem da caixa de entrada (Alt+I).
local run = { buf = nil, win = nil, job = nil, input_win = nil, last_file = nil, code_win = nil }
local build = vim.fn.stdpath("cache") .. "/rice-run"
local inputs = vim.fn.stdpath("state") .. "/rice-run"

-- Cada arquivo de código tem sua própria entrada, guardada em disco.
local function input_path(file)
	return inputs .. "/" .. vim.fn.fnamemodify(file, ":t") .. "-" .. vim.fn.sha256(file):sub(1, 12) .. ".in"
end

-- Acha um buffer pelo caminho exato. vim.fn.bufnr() trata o nome como padrão:
-- em "[saida]", os colchetes casariam com qualquer letra s, a, i ou d.
local function find_buf(path)
	for _, buf in ipairs(vim.api.nvim_list_bufs()) do
		if vim.api.nvim_buf_get_name(buf) == path then return buf end
	end
	return -1
end

-- O arquivo de código a rodar: o dono da caixa de entrada, o buffer atual se for
-- um arquivo de verdade ou, no painel de saída, o último arquivo de código usado.
-- Arquivos de entrada são reconhecidos pela pasta: ao abrir um, o Neovim avisa
-- que entrou no buffer antes de ele ser marcado como entrada.
local function is_code(buf)
	local name = vim.api.nvim_buf_get_name(buf)
	return vim.bo[buf].buftype == "" and name ~= "" and not vim.b[buf].rice_target
		and name:sub(1, #inputs + 1) ~= inputs .. "/"
end

local function code_file()
	if vim.b.rice_target then return vim.b.rice_target end
	local name = vim.api.nvim_buf_get_name(0)
	if vim.bo.buftype == "" and name ~= "" then return name end
	return run.last_file
end

vim.api.nvim_create_autocmd({ "BufEnter", "WinEnter" }, {
	callback = function(args)
		if is_code(args.buf) then
			run.last_file = vim.api.nvim_buf_get_name(args.buf)
			run.code_win = vim.api.nvim_get_current_win()
		end
	end,
})

-- Coluna da direita: entrada em cima (maior) e saída embaixo (40%).
-- Só ajusta alturas com as duas na mesma coluna; sozinha, a janela ocupa tudo.
local function balance()
	if run.win and vim.api.nvim_win_is_valid(run.win) and run.input_win and vim.api.nvim_win_is_valid(run.input_win) then
		local total = vim.api.nvim_win_get_height(run.win) + vim.api.nvim_win_get_height(run.input_win)
		vim.api.nvim_win_set_height(run.win, math.max(5, math.floor(total * 0.4)))
	end
end

-- Trocas internas de janela sem eventos: passar pela saída (que tira do insert)
-- no meio do caminho não pode decidir o modo da janela onde o cursor termina.
local function quietly(fn)
	local saved = vim.o.eventignore
	vim.o.eventignore = "all"
	local ok, err = pcall(fn)
	vim.o.eventignore = saved
	if not ok then error(err) end
end

-- Divide sem eventos: a janela nova nasce mostrando o código e seria tomada por ele.
local function new_column()
	vim.cmd("noautocmd botright vsplit")
	vim.api.nvim_win_set_width(0, math.max(40, math.floor(vim.o.columns * 0.35)))
end

-- A saída esperada fica ao lado da entrada, com .out no lugar de .in.
local function expected_path(file)
	return (input_path(file):gsub("%.in$", ".out"))
end

-- Linhas de uma caixa: do buffer aberto (mesmo sem salvar) ou do disco.
local function box_lines(path)
	local buf = find_buf(path)
	return buf ~= -1 and vim.api.nvim_buf_get_lines(buf, 0, -1, false)
		or (vim.fn.filereadable(path) == 1 and vim.fn.readfile(path) or {})
end

local function input_text(file)
	local text = table.concat(box_lines(input_path(file)), "\n")
	return text:match("%S") and (text .. "\n") or nil
end

local function has(tool) return vim.fn.executable(tool) == 1 end

-- Passos (comandos em sequência) para o arquivo atual, ou nil e um motivo.
local function steps_for(file, buf)
	local ft, bin = vim.bo[buf].filetype, build .. "/" .. vim.fn.fnamemodify(file, ":t:r")
	local text = table.concat(vim.api.nvim_buf_get_lines(buf, 0, -1, false), "\n")
	if ft == "c" then
		return { { "gcc", "-std=c17", "-Wall", "-Wextra", "-g", file, "-o", bin, "-lm" }, { bin } }
	elseif ft == "cpp" then
		-- Sanitizers acusam overflow de int e acesso fora da memória em tempo de execução.
		return { { "g++", "-std=c++20", "-O2", "-Wall", "-Wextra", "-Wshadow",
			"-fsanitize=address,undefined", "-g", file, "-o", bin }, { bin } }
	elseif ft == "nasm" then
		if not has("nasm") then return nil, "nasm não está instalado: sudo pacman -S nasm" end
		-- Com "global main" o programa usa a libc e é ligado pelo gcc; com _start, pelo ld.
		local link = text:match("global%s+main") and { "gcc", "-no-pie", bin .. ".o", "-o", bin } or { "ld", bin .. ".o", "-o", bin }
		return { { "nasm", "-f", "elf64", "-g", "-F", "dwarf", file, "-o", bin .. ".o" }, link, { bin } }
	elseif ft == "asm" then
		local start = text:match("_start") and { "-nostdlib", "-static" } or {}
		if has("aarch64-linux-gnu-gcc") and has("qemu-aarch64") and (text:match("%f[%w]x[0-9]+%f[^%w]") or text:match("svc")) then
			return { vim.list_extend({ "aarch64-linux-gnu-gcc", "-static", file, "-o", bin }, start), { "qemu-aarch64", bin } }
		elseif text:match("svc") or text:match("%f[%w]x[0-9]+,") then
			return nil, "ARM precisa de aarch64-linux-gnu-gcc e qemu-user (qemu-aarch64)"
		end
		return { vim.list_extend({ "gcc", file, "-o", bin }, start), { bin } }
	elseif ft == "python" then return { { "python3", file } }
	elseif ft == "lua" then return { { "lua", file } }
	elseif ft == "sh" or ft == "bash" then return { { "bash", file } }
	end
	return nil, "sem regra para rodar arquivos do tipo '" .. (ft ~= "" and ft or "?") .. "'"
end

-- Abre (ou reaproveita) o painel à direita sem tirar o foco do código.
local function panel()
	if not (run.buf and vim.api.nvim_buf_is_valid(run.buf)) then
		run.buf = vim.api.nvim_create_buf(false, true)
		vim.bo[run.buf].bufhidden = "hide"
		vim.api.nvim_buf_set_name(run.buf, "[saida]")
		-- q fecha o painel e para o programa, se ainda estiver rodando.
		vim.keymap.set("n", "q", function()
			if run.job then vim.fn.jobstop(run.job) end
			if run.win and vim.api.nvim_win_is_valid(run.win) then vim.api.nvim_win_close(run.win, true) end
		end, { buffer = run.buf, desc = "Fechar a saída" })
	end
	if not (run.win and vim.api.nvim_win_is_valid(run.win)) then quietly(function()
		local code = vim.api.nvim_get_current_win()
		if run.input_win and vim.api.nvim_win_is_valid(run.input_win) then
			-- Com a entrada aberta, a saída fica logo abaixo dela.
			vim.api.nvim_set_current_win(run.input_win)
			vim.cmd("noautocmd belowright split")
		else
			new_column()
		end
		run.win = vim.api.nvim_get_current_win()
		vim.api.nvim_win_set_buf(run.win, run.buf)
		balance()
		for option, value in pairs({ number = false, relativenumber = false, signcolumn = "no",
			wrap = true, list = false, cursorline = false, winfixwidth = true }) do
			vim.wo[run.win][option] = value
		end
		vim.api.nvim_set_current_win(code)
	end) end
	vim.bo[run.buf].modifiable = true
	vim.api.nvim_buf_set_lines(run.buf, 0, -1, false, {})
	vim.bo[run.buf].modifiable = false
end

local ns = vim.api.nvim_create_namespace("rice-run")

local function write(lines, group)
	if not vim.api.nvim_buf_is_valid(run.buf) then return end
	local first = vim.api.nvim_buf_line_count(run.buf)
	if first == 1 and vim.api.nvim_buf_get_lines(run.buf, 0, 1, false)[1] == "" then first = 0 end
	vim.bo[run.buf].modifiable = true    -- a saída só muda por aqui; ninguém digita nela
	vim.api.nvim_buf_set_lines(run.buf, first, -1, false, lines)
	vim.bo[run.buf].modifiable = false
	if group then
		for i = first, first + #lines - 1 do
			vim.api.nvim_buf_set_extmark(run.buf, ns, i, 0, { line_hl_group = group })
		end
	end
	if run.win and vim.api.nvim_win_is_valid(run.win) then
		vim.api.nvim_win_set_cursor(run.win, { vim.api.nvim_buf_line_count(run.buf), 0 })
	end
end

local function trim_tail(lines)
	local out = vim.list_slice(lines)
	while #out > 0 and not out[#out]:match("%S") do table.remove(out) end
	return out
end

-- Exemplos ao lado do código: a.cpp -> a1.in/a1.out, a2.in/a2.out... em ordem numérica.
local function find_tests(file)
	local dir, name = vim.fn.fnamemodify(file, ":h"), vim.fn.fnamemodify(file, ":t:r")
	local tests = {}
	for entry, kind in vim.fs.dir(dir) do
		local n = kind ~= "directory" and entry:sub(1, #name) == name and entry:sub(#name + 1):match("^(%d+)%.in$")
		if n then
			local base = dir .. "/" .. name .. n
			local out = vim.fn.filereadable(base .. ".out") == 1 and vim.fn.readfile(base .. ".out") or nil
			table.insert(tests, { n = tonumber(n), label = name .. n, input = vim.fn.readfile(base .. ".in"), output = out })
		end
	end
	table.sort(tests, function(a, b) return a.n < b.n end)
	return tests
end

-- Caixas de entrada (Alt+I) e de saída esperada (Alt+O): vários casos separados
-- por uma linha só com --- (três ou mais traços). Linhas em branco nas pontas são ignoradas.
local function split_cases(lines)
	local cases, cur = {}, {}
	local function close()
		while #cur > 0 and not cur[1]:match("%S") do table.remove(cur, 1) end
		cur = trim_tail(cur)
		if #cur > 0 then table.insert(cases, cur) end
		cur = {}
	end
	for _, line in ipairs(lines) do
		if line:match("^%-%-%-+%s*$") then close() else table.insert(cur, line) end
	end
	close()
	return cases
end

-- Compara linha a linha ignorando espaços no fim da linha e linhas vazias no fim.
local function normalize(lines)
	local out = {}
	for i, line in ipairs(lines) do out[i] = (line:gsub("%s+$", "")) end
	while #out > 0 and out[#out] == "" do table.remove(out) end
	return out
end

local TEST_TIMEOUT_MS = 10000
-- Sem isso o UBSan só avisa e o programa segue com código 0 (o caso passaria como OK).
local SANITIZER_ENV = { UBSAN_OPTIONS = "halt_on_error=1:print_stacktrace=1" }

-- Roda o programa com cada entrada e confere com a saída esperada (se houver).
local function run_tests(cmd, file, tests, gen)
	local cwd = vim.fn.fnamemodify(file, ":h")
	local passed, failed = 0, 0
	write({ string.format("$ %s  (%d casos)", vim.fn.fnamemodify(cmd[#cmd], ":t"), #tests) }, "Comment")

	local function case(i)
		if run.gen ~= gen then return end
		local t = tests[i]
		if not t then
			local total = passed + failed
			return write({ "", string.format("[ %s ] %d/%d casos certos", failed == 0 and "OK" or "FAIL", passed, total) },
				failed == 0 and "DiagnosticOk" or "DiagnosticError")
		end
		local stdout, stderr, timed_out = {}, {}, false
		local started = vim.uv.hrtime()
		local job = vim.fn.jobstart(cmd, {
			cwd = cwd,
			env = SANITIZER_ENV,
			stdout_buffered = true,
			stderr_buffered = true,
			on_stdout = function(_, data) stdout = data or {} end,
			on_stderr = function(_, data) stderr = data or {} end,
			on_exit = function(_, code)
				if run.gen ~= gen then return end
				run.job = nil
				local secs = (vim.uv.hrtime() - started) / 1e9
				local got = normalize(stdout)
				if timed_out or code ~= 0 then
					failed = failed + 1
					write({ string.format("caso %s: ERRO  %s", t.label,
						timed_out and string.format("passou de %d s", TEST_TIMEOUT_MS / 1000) or ("saiu com " .. code)) }, "DiagnosticError")
					-- Mensagem do sanitizer / erro de execução.
					local err = normalize(stderr)
					if #err > 0 then write(vim.tbl_map(function(l) return "  " .. l end, err), "WarningMsg") end
				elseif not t.output then
					write({ string.format("caso %s: sem saída esperada, saída obtida:", t.label) }, "WarningMsg")
					write(vim.tbl_map(function(l) return "  " .. l end, got))
				else
					local want = normalize(t.output)
					if vim.deep_equal(want, got) then
						passed = passed + 1
						write({ string.format("caso %s: OK  (%.2f s)", t.label, secs) }, "DiagnosticOk")
					else
						failed = failed + 1
						write({ string.format("caso %s: ERRO  (- esperado, + obtido)", t.label) }, "DiagnosticError")
						local diff = vim.diff(table.concat(want, "\n") .. "\n", table.concat(got, "\n") .. "\n", { ctxlen = 2 })
						for _, line in ipairs(vim.split(diff, "\n", { trimempty = true })) do
							local c = line:sub(1, 1)
							if line:match("^%-%-%-") or line:match("^%+%+%+") then
								-- cabeçalho de arquivo do diff unificado: irrelevante aqui
							elseif c == "-" then write({ "  " .. line }, "Removed")
							elseif c == "+" then write({ "  " .. line }, "Added")
							elseif c == "@" then write({ "  " .. line }, "Comment")
							else write({ "  " .. line }) end
						end
					end
				end
				case(i + 1)
			end,
		})
		if job <= 0 then
			return write({ "[ FAIL ] não foi possível executar " .. cmd[1] }, "DiagnosticError")
		end
		run.job = job
		vim.fn.chansend(job, table.concat(t.input, "\n") .. "\n")
		vim.fn.chanclose(job, "stdin")
		vim.defer_fn(function()
			if run.job == job then timed_out = true; vim.fn.jobstop(job) end
		end, TEST_TIMEOUT_MS)
	end
	case(1)
end

-- Modo PLACA: compila e grava pelo PlatformIO e mostra o serial no painel.
-- what: "upload" (Ctrl+R: grava e abre o serial), "build" (só compila) ou "monitor" (só o serial).
local BOARD_MAX_LINES = 5000    -- o serial pode ficar horas aberto; as linhas antigas saem

-- Recebe os pedaços da saída e escreve linhas limpas. Uma linha sem \n no fim
-- (Serial.print) já aparece e é reescrita quando chega o resto.
local function board_output()
	local rest, shown = "", false
	local function clean(line)
		-- O Neovim entrega o byte NUL como \n dentro da linha.
		line = line:gsub("\27%[[%d;?]*[%a]", ""):gsub("\r+$", ""):gsub("^.*\r", "")
		return (line:gsub("[%z\1-\8\10-\31]", ""))
	end
	return function(_, data)
		if not data or not vim.api.nvim_buf_is_valid(run.buf) then return end
		data[1] = rest .. data[1]
		rest = table.remove(data)
		local lines = vim.tbl_map(clean, data)
		local tail = clean(rest)
		if shown then
			vim.bo[run.buf].modifiable = true
			vim.api.nvim_buf_set_lines(run.buf, -2, -1, false, {})
			vim.bo[run.buf].modifiable = false
		end
		shown = tail ~= ""
		if shown then table.insert(lines, tail) end
		if #lines > 0 then write(lines) end
		local extra = vim.api.nvim_buf_line_count(run.buf) - BOARD_MAX_LINES
		if extra > 0 then
			vim.bo[run.buf].modifiable = true
			vim.api.nvim_buf_set_lines(run.buf, 0, extra, false, {})
			vim.bo[run.buf].modifiable = false
		end
	end
end

local function run_board(root, what)
	run.gen = (run.gen or 0) + 1
	local gen = run.gen
	if run.job then
		-- Espera o serial antigo soltar a porta antes de gravar.
		vim.fn.jobstop(run.job)
		vim.fn.jobwait({ run.job }, 2000)
		run.job = nil
	end
	panel()
	if not has("pio") then
		return write({ "[ !! ] PlatformIO não está instalado: sudo pacman -S platformio-core" }, "WarningMsg")
	end
	local ini = "\n" .. table.concat(vim.fn.readfile(root .. "/platformio.ini"), "\n")
	local upload, monitor = { "pio", "run", "-t", "upload" }, { "pio", "device", "monitor" }
	-- Sem monitor_speed o PlatformIO usa 9600, e o ESP32 fala a 115200.
	if not ini:match("\nmonitor_speed%s*=") then vim.list_extend(monitor, { "-b", "115200" }) end

	-- Porta escrita no platformio.ini (ou gravação por Wi-Fi): quem decide é o PlatformIO.
	local port = board_ports()[1]
	local problem
	if not port then
		problem = "nenhuma placa na USB (o cabo precisa ser de dados)"
	elseif vim.fn.filewritable(port) == 0 then
		problem = "sem permissão em " .. port .. ": sudo usermod -aG uucp $USER e entre de novo na sessão"
	end
	local can_upload = not problem or ini:match("\nupload_port%s*=") or ini:match("\nupload_protocol%s*=")
	local can_monitor = not problem or ini:match("\nmonitor_port%s*=")

	local steps
	if what == "build" then
		steps, problem = { { "pio", "run" } }, nil
	elseif what == "monitor" then
		steps = can_monitor and { monitor } or {}
		if can_monitor then problem = nil end
	elseif can_upload then
		steps = can_monitor and { upload, monitor } or { upload }
		problem = nil
	else
		steps = { { "pio", "run" } }    -- sem placa, pelo menos confere se compila
	end
	if problem then write({ "[ !! ] " .. problem }, "WarningMsg") end

	local function step(index)
		local cmd = steps[index]
		if not cmd then return end
		local started = vim.uv.hrtime()
		write({ "$ " .. table.concat(cmd, " ") }, "Comment")
		-- O serial do PlatformIO exige um terminal (pty); a largura limita as linhas de ===== ao painel.
		local job = vim.fn.jobstart(cmd, {
			cwd = root,
			pty = true,
			width = 60,
			env = { PLATFORMIO_NO_ANSI = "true", TERM = "dumb" },
			on_stdout = (function()
				local output = board_output()
				return function(id, data) if run.gen == gen then output(id, data) end end
			end)(),
			on_exit = function(_, code)
				if run.gen ~= gen then return end
				run.job = nil
				if code == 0 and index < #steps then return step(index + 1) end
				if cmd == monitor then return write({ "", "[ serial fechado ]" }, "Comment") end
				write({ "", string.format("[ %s ] saiu com %d em %.2f s", code == 0 and "OK" or "FAIL", code,
					(vim.uv.hrtime() - started) / 1e9) }, code == 0 and "DiagnosticOk" or "DiagnosticError")
			end,
		})
		if job <= 0 then return write({ "[ FAIL ] não foi possível executar " .. cmd[1] }, "DiagnosticError") end
		run.job = job
	end
	step(1)
end

-- O arquivo a rodar, já salvo, e o buffer dele.
local function saved_code()
	local file = code_file()
	if not file then return vim.notify("Salve o arquivo antes de rodar", vim.log.levels.WARN) end
	local buf = find_buf(file)
	if buf == -1 then buf = vim.fn.bufadd(file); vim.fn.bufload(buf) end
	run.last_file = file
	vim.cmd("silent! update")
	vim.api.nvim_buf_call(buf, function() vim.cmd("silent! update") end)
	return file, buf
end

-- Só compilar / só serial (menu do Espaço): valem apenas no modo PLACA.
local function board_only(what)
	local file, buf = saved_code()
	if not file then return end
	local root = board_root(file, buf)
	if not root then return vim.notify("Este arquivo não é de um projeto de placa (falta o platformio.ini)", vim.log.levels.WARN) end
	run_board(root, what)
end

local function run_file()
	local file, buf = saved_code()
	if not file then return end
	local root = board_root(file, buf)
	if root then return run_board(root, "upload") end
	local steps, reason = steps_for(file, buf)
	-- Prioridade: caixas (entrada com --- ou saída esperada preenchida), depois
	-- exemplos a1.in/a1.out da pasta; sem nada disso, uma execução comum.
	local ins, outs = split_cases(box_lines(input_path(file))), split_cases(box_lines(expected_path(file)))
	local tests, mismatch = {}, nil
	if #outs > 0 or #ins > 1 then
		for i = 1, math.max(#ins, #outs) do
			tests[i] = { label = tostring(i), input = ins[i] or {}, output = outs[i] }
		end
		if #outs > 0 and #ins ~= #outs then
			mismatch = string.format("[ !! ] entrada tem %d casos e saída esperada tem %d", #ins, #outs)
		end
	else
		tests = find_tests(file)
	end
	local stdin = #tests == 0 and input_text(file) or nil
	run.gen = (run.gen or 0) + 1
	local gen = run.gen
	if run.job then vim.fn.jobstop(run.job) end
	panel()
	if not steps then return write({ "[ !! ] " .. reason }, "WarningMsg") end
	vim.fn.mkdir(build, "p")
	local started = vim.uv.hrtime()
	if #tests > 0 then
		write({ string.format("< testes: %s .. %s", tests[1].label, tests[#tests].label) }, "Comment")
		if mismatch then write({ mismatch }, "WarningMsg") end
	elseif stdin then
		-- Mostra o que vai para o programa; strtrans deixa caracteres invisíveis à vista.
		local lines = vim.split(stdin, "\n", { trimempty = true })
		local shown = vim.fn.strtrans(lines[1] or ""):sub(1, 40)
		write({ string.format("< entrada: %s%s", shown, #lines > 1 and string.format("  (+%d linhas)", #lines - 1) or "") }, "Comment")
	end

	local function step(index)
		local cmd = steps[index]
		-- Mostra só os nomes dos arquivos; o caminho completo não cabe no painel.
		local shown = vim.tbl_map(function(arg)
			return (arg == file or arg:find(build, 1, true) == 1) and vim.fn.fnamemodify(arg, ":t") or arg
		end, cmd)
		write({ "$ " .. table.concat(shown, " ") }, "Comment")
		local function output(_, data)
			if data then
				if data[#data] == "" then table.remove(data) end
				if #data > 0 then write(data) end
			end
		end
		run.job = vim.fn.jobstart(cmd, {
			cwd = vim.fn.fnamemodify(file, ":h"),
			env = SANITIZER_ENV,
			on_stdout = output,
			on_stderr = output,
			on_exit = function(_, code)
				if run.gen ~= gen then return end
				run.job = nil
				if code == 0 and index < #steps then
					if index + 1 == #steps and #tests > 0 then return run_tests(steps[#steps], file, tests, gen) end
					return step(index + 1)
				end
				local ms = (vim.uv.hrtime() - started) / 1e6
				write({ "", string.format("[ %s ] saiu com %d em %.2f s", code == 0 and "OK" or "FAIL", code, ms / 1000) },
					code == 0 and "DiagnosticOk" or "DiagnosticError")
			end,
		})
		if run.job <= 0 then
			run.job = nil
			write({ "[ FAIL ] não foi possível executar " .. cmd[1] }, "DiagnosticError")
		else
			-- Só o programa (último passo) recebe a entrada; o compilador não.
			if index == #steps and stdin then vim.fn.chansend(run.job, stdin) end
			vim.fn.chanclose(run.job, "stdin")
		end
	end
	-- Interpretados (um passo só) vão direto para os testes.
	if #steps == 1 and #tests > 0 then return run_tests(steps[1], file, tests, gen) end
	step(1)
end

map({ "n", "i", "x" }, "<C-r>", run_file, { desc = "Compilar e rodar o arquivo" })

-- Carrega na caixa a entrada de um arquivo de código.
local function show_input(file)
	vim.api.nvim_win_call(run.input_win, function()
		vim.cmd("edit " .. vim.fn.fnameescape(input_path(file)))
		local buf = vim.api.nvim_get_current_buf()
		vim.b[buf].rice_target = file
		vim.bo[buf].filetype = "text"
	end)
	vim.wo[run.input_win].winbar = " entrada: " .. vim.fn.fnamemodify(file, ":t") .. "   (casos separados por ---)"
end

-- Carrega na caixa a saída esperada de um arquivo de código.
local function show_expected(file)
	vim.api.nvim_win_call(run.input_win, function()
		vim.cmd("edit " .. vim.fn.fnameescape(expected_path(file)))
		local buf = vim.api.nvim_get_current_buf()
		vim.b[buf].rice_target = file
		vim.bo[buf].filetype = "text"
	end)
	vim.wo[run.input_win].winbar = " saída esperada: " .. vim.fn.fnamemodify(file, ":t") .. "   (casos separados por ---)"
end

-- A vaga de cima da coluna mostra a entrada (Alt+I) ou a saída esperada (Alt+O).
run.slot = "input"

local function show_slot(file)
	if run.slot == "tests" then show_expected(file) else show_input(file) end
end

-- Alt+I / Alt+O: abre a caixa; se ela já mostra o outro tipo, troca; se mostra o mesmo, fecha.
local function toggle_box(kind)
	if run.input_win and vim.api.nvim_win_is_valid(run.input_win) and run.slot ~= kind then
		local file = code_file()
		if not file then return end
		run.slot = kind
		show_slot(file)
		vim.api.nvim_set_current_win(run.input_win)
		vim.cmd.startinsert()
		return
	end
	run.slot = kind
	if run.input_win and vim.api.nvim_win_is_valid(run.input_win) then
		local was_here = vim.api.nvim_get_current_win() == run.input_win
		quietly(function()
			vim.api.nvim_win_close(run.input_win, true)
			-- Fechada de dentro, volta para o código em vez de cair na saída.
			if was_here and run.code_win and vim.api.nvim_win_is_valid(run.code_win) then
				vim.api.nvim_set_current_win(run.code_win)
			end
		end)
		run.input_win = nil
		if was_here then vim.cmd.startinsert() end
		return
	end
	local file = code_file()
	if not file then return vim.notify("Abra um arquivo de código antes de criar a entrada", vim.log.levels.WARN) end
	vim.fn.mkdir(inputs, "p")
	-- A entrada fica em cima da saída, na mesma coluna; sem saída, ocupa a coluna toda.
	quietly(function()
		if run.win and vim.api.nvim_win_is_valid(run.win) then
			vim.api.nvim_set_current_win(run.win)
			vim.cmd("aboveleft split")
		else
			new_column()
		end
	end)
	run.input_win = vim.api.nvim_get_current_win()
	show_slot(file)
	vim.wo[run.input_win].number = false
	vim.wo[run.input_win].signcolumn = "no"
	balance()
	vim.cmd.startinsert()
end

local function toggle_input() toggle_box("input") end
local function toggle_tests() toggle_box("tests") end

map({ "n", "i", "x" }, "<A-i>", toggle_input, { desc = "Caixa de entrada do Ctrl+R" })
map({ "n", "i", "x" }, "<A-o>", toggle_tests, { desc = "Caixa de saída esperada do Ctrl+R" })

-- Alt+1 código, Alt+2 entrada, Alt+3 saída (de cima para baixo na coluna).
-- Se a janela não existe, o atalho cria. Na saída, sai do modo inserção.
local function go(which)
	if which == 1 then
		local win = run.code_win
		if not (win and vim.api.nvim_win_is_valid(win)) then
			for _, w in ipairs(vim.api.nvim_tabpage_list_wins(0)) do
				if is_code(vim.api.nvim_win_get_buf(w)) then win = w break end
			end
		end
		if win then vim.api.nvim_set_current_win(win); vim.cmd.startinsert() end
	elseif which == 2 then
		if run.input_win and vim.api.nvim_win_is_valid(run.input_win) then
			vim.api.nvim_set_current_win(run.input_win)
			vim.cmd.startinsert()
		else
			toggle_input()
		end
	else
		if not (run.win and vim.api.nvim_win_is_valid(run.win)) then panel() end
		vim.api.nvim_set_current_win(run.win)
		vim.cmd.stopinsert()
	end
end

-- Alt+setas andam pelas janelas conforme a posição na tela. No código,
-- Alt+↑/↓ continuam movendo a linha; na coluna da direita, trocam entre entrada e saída.
local function in_column()
	local win = vim.api.nvim_get_current_win()
	return win == run.win or win == run.input_win
end

map({ "n", "i", "x" }, "<A-Left>", function() go(1) end, { desc = "Ir para o código" })
map({ "n", "i", "x" }, "<A-Right>", function() if not in_column() then go(2) end end, { desc = "Ir para a entrada" })
map({ "n", "i" }, "<A-Up>", function()
	if in_column() then go(2) else move_line(-1) end
end, { desc = "Mover linha para cima / ir para a entrada" })
map({ "n", "i" }, "<A-Down>", function()
	if in_column() then go(3) else move_line(1) end
end, { desc = "Mover linha para baixo / ir para a saída" })

-- Arquivos que o Ctrl+R sabe rodar já abrem com entrada e saída à direita.
local runnable = { c = true, cpp = true, nasm = true, asm = true, python = true, lua = true, sh = true, bash = true }

local function open_all()
	local code = vim.api.nvim_get_current_win()
	if not (run.win and vim.api.nvim_win_is_valid(run.win)) then
		panel()
		write({ "Ctrl+R compila e roda" }, "Comment")
	end
	if not (run.input_win and vim.api.nvim_win_is_valid(run.input_win)) then
		toggle_input()
	end
	vim.api.nvim_set_current_win(code)
	vim.cmd.startinsert()
end

vim.api.nvim_create_autocmd("VimEnter", {
	callback = function()
		if not is_code(0) then return end
		if board_root(vim.api.nvim_buf_get_name(0), 0) then
			-- Placa: só a saída; a caixa de entrada não serve para o serial.
			vim.schedule(function()
				panel()
				write({ "Ctrl+R grava na placa e abre o serial" }, "Comment")
			end)
		elseif runnable[vim.bo.filetype] then
			vim.schedule(open_all)
		end
	end,
})

-- Trocou de arquivo de código: a caixa passa a mostrar a entrada (ou os testes) dele.
vim.api.nvim_create_autocmd("BufEnter", {
	callback = function(args)
		if not (is_code(args.buf) and runnable[vim.bo[args.buf].filetype]) then return end
		if not (run.input_win and vim.api.nvim_win_is_valid(run.input_win)) then return end
		local file = vim.api.nvim_buf_get_name(args.buf)
		local shown = vim.b[vim.api.nvim_win_get_buf(run.input_win)].rice_target
		if shown ~= file then vim.schedule(function() show_slot(file) end) end
	end,
})

-- -----------------------------------------------------------------------------
-- 10. Terminal externo (sem terminal embutido)
-- -----------------------------------------------------------------------------
-- Ctrl+T abre um Kitty separado em ~/Vscode; a pasta é criada se não existir.
local function external_terminal()
	local dir = vim.fn.expand("~/Vscode")
	vim.fn.mkdir(dir, "p")
	vim.fn.jobstart({ "kitty", "--directory", dir }, { detach = true })
end

map({ "n", "i", "x" }, "<C-t>", external_terminal, { desc = "Terminal externo em ~/Vscode" })

-- -----------------------------------------------------------------------------
-- 11. Mapa de atalhos (which-key) e menu do Espaço
-- -----------------------------------------------------------------------------
-- F1, em qualquer modo, mostra todos os atalhos do modo atual com a descrição.
-- No modo normal, Espaço abre um menu curto; esperar um pouco mostra as opções.
map("n", "<leader>s", "<Cmd>update<CR>", { desc = "Salvar" })
map("n", "<leader>q", "<Cmd>confirm qa<CR>", { desc = "Sair" })
map("n", "<leader>o", "<Cmd>Org<CR>", { desc = "Organizar a indentação (:Org)" })
map("n", "<leader>r", run_file, { desc = "Compilar e rodar (Ctrl+R)" })
map("n", "<leader>b", function() board_only("build") end, { desc = "Placa: só compilar" })
map("n", "<leader>m", function() board_only("monitor") end, { desc = "Placa: só o serial" })
map("n", "<leader>i", toggle_input, { desc = "Caixa de entrada (Alt+I)" })
map("n", "<leader>e", toggle_tests, { desc = "Saída esperada (Alt+O)" })
map("n", "<leader>1", function() go(1) end, { desc = "Ir para o código" })
map("n", "<leader>2", function() go(2) end, { desc = "Ir para a entrada" })
map("n", "<leader>3", function() go(3) end, { desc = "Ir para a saída" })
map("n", "<leader>t", external_terminal, { desc = "Terminal externo (Ctrl+T)" })
map("n", "<leader>c", apply_theme, { desc = "Recarregar as cores do wallpaper" })
map("n", "<leader>u", "<Cmd>LwUpdate<CR>", { desc = "Atualizar os plugins" })

local wk = plugin("which-key")
if wk then
	wk.setup({
		preset = "modern",
		icons = { mappings = false },   -- sem ícones: o texto basta
		-- Só o menu do Espaço abre sozinho; o resto (g, z, ", ') só pelo F1.
		triggers = { { "<leader>", mode = "n" } },
	})
	map({ "n", "i", "x" }, "<F1>", function() wk.show({ global = true }) end, { desc = "Mapa de atalhos" })
	map("n", "<leader>?", function() wk.show({ global = true }) end, { desc = "Mapa de todos os atalhos" })
else
	-- Sem o which-key, F1 ainda lista os atalhos (os criados aqui têm descrição).
	map({ "n", "i", "x" }, "<F1>", "<Cmd>verbose map<CR>", { desc = "Lista de atalhos" })
end
