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

-- Mistura duas cores "#rrggbb" (t = 0 dá a primeira, 1 a segunda).
local function blend(a, b, t)
	local function ch(hex, i) return tonumber(hex:sub(i, i + 1), 16) end
	local out = "#"
	for _, i in ipairs({ 2, 4, 6 }) do
		out = out .. string.format("%02x", math.floor(ch(a, i) * (1 - t) + ch(b, i) * t + 0.5))
	end
	return out
end

-- O pywal.nvim usa só 3 cores (quase tudo sai em color6). Aqui cada tipo de código
-- ganha uma cor da paleta do wallpaper, então tudo continua mudando junto com ele.
local function vivid(c)
	local orange = blend(c.color1, c.color3, 0.5)   -- a paleta não tem laranja: mistura
	local lilac = blend(c.color4, c.color5, 0.5)    -- nem lilás: azul + rosa, para os tipos da std
	local styles = {
		{ { fg = c.color5 }, { "Keyword", "Statement", "Conditional", "Repeat", "Exception",
			"@keyword", "@keyword.conditional", "@keyword.repeat", "@keyword.exception",
			"@keyword.operator", "@keyword.function", "@keyword.modifier", "@keyword.type" } },
		{ { fg = c.color5, bold = true }, { "@keyword.return" } },
		{ { fg = c.color4, bold = true }, { "Function", "@function", "@function.builtin",
			"@function.method", "@constructor" } },
		{ { fg = c.color12 }, { "@function.call", "@function.method.call" } },
		{ { fg = c.color3 }, { "Type", "Typedef", "Structure", "StorageClass", "@type",
			"@type.builtin", "@type.definition" } },
		{ { fg = c.color2 }, { "String", "@string" } },
		{ { fg = c.color10 }, { "Character", "@character" } },
		{ { fg = c.color6, bold = true }, { "SpecialChar", "@string.escape", "@string.special" } },
		{ { fg = orange }, { "Number", "Float", "Boolean", "Constant", "@number", "@number.float",
			"@boolean", "@constant", "@constant.builtin" } },
		{ { fg = c.color6 }, { "PreProc", "Include", "Define", "Macro", "PreCondit",
			"@keyword.directive", "@keyword.directive.define", "@keyword.import",
			"@constant.macro", "@function.macro" } },
		{ { fg = c.color14 }, { "Operator", "@operator" } },
		{ { fg = c.color13 }, { "@variable.member", "@property", "@field" } },
		{ { fg = c.color11, italic = true }, { "@variable.parameter", "@parameter" } },
		{ { fg = c.foreground }, { "Identifier", "@variable" } },
		{ { fg = c.color1, italic = true }, { "@variable.builtin" } },
		{ { fg = c.color8 }, { "Delimiter", "@punctuation.delimiter" } },
		{ { fg = c.color7 }, { "@punctuation.bracket" } },
		{ { fg = c.color3, bold = true }, { "Label", "@label" } },   -- rótulos do Assembly
		{ { fg = c.color6, italic = true }, { "@module", "cppStdNamespace" } },   -- std:: e namespaces
		{ { fg = lilac }, { "cppStdType" } },                 -- vector, string...: cor diferente do int
		{ { fg = c.color12 }, { "cppFunctionCall" } },
		{ { fg = c.color6 }, { "Special", "@punctuation.special" } },
		{ { fg = c.color1, bold = true }, { "Todo", "@comment.todo", "@comment.error" } },
	}
	for _, s in ipairs(styles) do
		for _, group in ipairs(s[2]) do
			vim.api.nvim_set_hl(0, group, s[1])
		end
	end
end

-- Treesitter: cor por papel no código (campo, parâmetro, chamada...), não só por palavra.
-- O Neovim já traz o parser de C; outras linguagens usam quando o parser existir.
vim.api.nvim_create_autocmd("FileType", {
	callback = function(args)
		local lang = vim.treesitter.language.get_lang(args.match)
		if lang and vim.bo[args.buf].buftype == "" and pcall(vim.treesitter.language.add, lang) then
			pcall(vim.treesitter.start, args.buf, lang)
		end
	end,
})

-- C++ não tem parser do treesitter aqui, e a sintaxe antiga do Vim não conhece a
-- biblioteca padrão: vector, string, map... saíam sem cor. Aqui eles viram tipo,
-- std:: ganha cor própria e nome( vira chamada de função (if( e for( continuam
-- palavras de controle, porque palavra-chave vence esse padrão).
vim.api.nvim_create_autocmd("Syntax", {
	-- Grupo próprio: o synload.vim do Neovim apaga os do grupo padrão ao ligar a sintaxe.
	group = vim.api.nvim_create_augroup("RiceCppStd", { clear = true }),
	pattern = { "cpp", "arduino", "cuda" },
	callback = function(args)
		-- Este aviso chega antes do cpp.vim carregar (e ele limpa tudo): roda logo depois.
		vim.schedule(function()
			if not vim.api.nvim_buf_is_valid(args.buf) or vim.treesitter.highlighter.active[args.buf] then
				return
			end
			vim.api.nvim_buf_call(args.buf, function()
				vim.cmd([[
					syntax keyword cppStdType vector string string_view map multimap unordered_map
						\ set multiset unordered_set pair tuple array deque list forward_list queue
						\ priority_queue stack bitset optional variant any span function
						\ unique_ptr shared_ptr weak_ptr size_t ptrdiff_t int8_t int16_t int32_t
						\ int64_t uint8_t uint16_t uint32_t uint64_t istream ostream iostream
						\ stringstream istringstream ostringstream ifstream ofstream fstream
					syntax match cppStdNamespace "\<std\ze::"
					syntax match cppFunctionCall "\<\h\w*\ze\s*("
				]])
			end)
		end)
	end,
})

local function apply_theme()
	local pywal, core = plugin("pywal"), plugin("pywal.core")
	if pywal and core and vim.fn.filereadable(wal_file) == 1 then
		pywal.setup()
		local colors = core.get_colors()
		vivid(colors)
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
-- 6. :Org — organiza os espaços das linhas (arquivo inteiro ou seleção)
-- -----------------------------------------------------------------------------
-- :Org arruma o arquivo todo; :'<,'>Org (ou Espaço o na seleção) só o trecho.
-- Em todo arquivo: tira espaços do fim das linhas e esvazia linhas só de espaço.
-- C/C++ e afins: reindenta pela regra da linguagem e converte a indentação para TAB
--   (sobras de espaço são alinhamento, ex.: argumentos, e ficam).
-- Assembly: monta colunas — rótulo na margem, instrução com 1 TAB, operandos numa
--   coluna e comentários do fim da linha alinhados em cada bloco de código.
-- Outros sem regra: cada nível vira um TAB, arredondando sobras como "  mov".
-- Tudo vira um passo só de desfazer (Ctrl+Z).

-- Largura visual da indentação, contando o TAB até a próxima parada.
local function lead_width(lead, ts)
	local w = 0
	for c in lead:gmatch(".") do
		w = c == "\t" and (w + ts - w % ts) or (w + 1)
	end
	return w
end

local function tabify(lines, ts, keep_alignment)
	for i, line in ipairs(lines) do
		local lead = line:match("^[ \t]*")
		if lead ~= "" and line ~= lead then
			local width = lead_width(lead, ts)
			local new
			if keep_alignment then
				new = string.rep("\t", math.floor(width / ts)) .. string.rep(" ", width % ts)
			else
				new = string.rep("\t", math.max(1, math.floor((width + ts / 2) / ts)))
			end
			lines[i] = new .. line:sub(#lead + 1)
		end
	end
end

-- ---- C e parecidos: if( for( while( switch( colados ---------------------------
-- Tira o espaço entre a palavra e o "(" só no código: strings, comentários
-- (// e /* */, mesmo os de várias linhas) e linhas #if do pré-processador ficam.
local C_LIKE = { c = true, cpp = true, cuda = true, objc = true, objcpp = true,
	arduino = true, java = true, javascript = true, typescript = true, cs = true, glsl = true }
local GLUE_KW = { "if", "for", "while", "switch" }

local function glue(code)
	for _, kw in ipairs(GLUE_KW) do
		code = code:gsub("%f[%w_]" .. kw .. "%s+%(", kw .. "(")
	end
	return code
end

local function glue_keywords(lines)
	local in_block = false
	for i, line in ipairs(lines) do
		if in_block or not line:match("^%s*#") then
			local out, start, j, n = {}, 1, 1, #line
			local function code_until(k)   -- trecho de código: cola
				out[#out + 1] = glue(line:sub(start, k))
				start = k + 1
			end
			local function raw_until(k)    -- string ou comentário: intacto
				out[#out + 1] = line:sub(start, k)
				start = k + 1
			end
			while j <= n do
				if in_block then
					local e = line:find("*/", j, true)
					j = e and e + 2 or n + 1
					in_block = not e
					raw_until(j - 1)
				else
					local c, two = line:sub(j, j), line:sub(j, j + 1)
					if two == "//" then
						code_until(j - 1)
						j = n + 1
						raw_until(n)
					elseif two == "/*" then
						code_until(j - 1)
						in_block = true
						j = j + 2
					elseif c == '"' or c == "'" then
						code_until(j - 1)
						local k = j + 1
						while k <= n and line:sub(k, k) ~= c do
							k = k + (line:sub(k, k) == "\\" and 2 or 1)
						end
						j = k + 1
						raw_until(math.min(k, n))
					else
						j = j + 1
					end
				end
			end
			if start <= n then
				if in_block then raw_until(n) else code_until(n) end
			end
			lines[i] = table.concat(out)
		end
	end
end

-- ---- Assembly ---------------------------------------------------------------
-- Comentário de cada dialeto: NASM usa ;, GAS (o .s/.S, que cobre ARM) usa //.
local ASM_COMMENT = { nasm = ";", asm = "//" }
-- Ficam na margem: seções, símbolos globais e afins (com ou sem o ponto do GAS).
local ASM_TOPLEVEL = {}
for _, k in ipairs({ "section", "segment", "global", "globl", "extern", "bits", "default",
	"cpu", "org", "text", "data", "bss", "rodata", "type", "size", "arch", "syntax",
	"file", "ident", "intel_syntax", "att_syntax", "thumb", "arm", "fpu" }) do
	ASM_TOPLEVEL[k] = true
end
-- "msg db 'oi'" — nome sem dois-pontos antes destes também é rótulo.
local ASM_DATA = {}
for _, k in ipairs({ "db", "dw", "dd", "dq", "dt", "do", "dy", "dz", "resb", "resw",
	"resd", "resq", "rest", "reso", "resy", "resz", "equ", "times", "incbin", "istruc" }) do
	ASM_DATA[k] = true
end
local ASM_OPCOL_MAX = 8   -- operandos alinham até aqui; mnemônicos maiores levam 1 espaço

-- Separa código e comentário, ignorando o marcador dentro de '...', "..." e `...`.
local function split_comment(s, marker)
	local quote
	local i = 1
	while i <= #s do
		local c = s:sub(i, i)
		if quote then
			if c == quote then quote = nil end
		elseif c == "'" or c == '"' or c == "`" then
			quote = c
		elseif s:sub(i, i + #marker - 1) == marker then
			return s:sub(1, i - 1), s:sub(i)
		end
		i = i + 1
	end
	return s, nil
end

-- Divide o código (sem espaço nas pontas) em rótulo, mnemônico e operandos.
local function parse_asm(code)
	local c0 = code:sub(1, 1)
	if c0 == "%" or c0 == "#" or c0 == "[" then
		return { raw = code }   -- pré-processador e [bits 64]: margem, sem mexer no meio
	end
	local label, rest = code:match("^([%w_%.%$@%?]+:)%s*(.*)$")
	if not label then
		local first, second = code:match("^([%w_%.%$@%?]+)%s+(%S+)")
		if first and ASM_DATA[second:lower()] then
			label, rest = first, code:sub(#first + 1):match("^%s*(.*)$")
		else
			rest = code
		end
	end
	local mnem, ops = rest:match("^(%S+)%s*(.-)$")
	local top = mnem and not label and ASM_TOPLEVEL[mnem:lower():gsub("^%.", "")]
	return { label = label, mnem = mnem, ops = ops or "", top = top }
end

local function asm_layout(lines, marker)
	local items = {}
	local opcol = 0
	for i, line in ipairs(lines) do
		local lead = line:match("^[ \t]*")
		local code, comment = split_comment(line, marker)
		code = vim.trim(code)
		comment = comment and comment:gsub("%s+$", "")
		local it = { comment = comment, indented = lead ~= "" }
		if code ~= "" then
			it.p = parse_asm(code)
			if it.p.mnem and not it.p.top then
				opcol = math.max(opcol, #it.p.mnem + 1)
			end
		end
		items[i] = it
	end
	opcol = math.min(opcol, ASM_OPCOL_MAX)

	for _, it in ipairs(items) do
		local p = it.p
		if p then
			if p.raw then
				it.code = p.raw
			elseif p.top then
				it.code = p.mnem .. (p.ops ~= "" and (" " .. p.ops) or "")
			else
				local s = p.label or ""
				if p.mnem then
					s = s .. "\t" .. p.mnem
					if p.ops ~= "" then
						s = s .. string.rep(" ", math.max(1, opcol - #p.mnem)) .. p.ops
					end
				end
				it.code = s
			end
		end
	end

	-- Comentários do fim da linha: mesma coluna dentro de cada bloco de código
	-- (linhas seguidas com código; linha vazia ou só comentário separa blocos).
	local i = 1
	while i <= #items do
		if items[i].code then
			local j, col = i, 0
			while j <= #items and items[j].code do
				if items[j].comment then
					col = math.max(col, vim.fn.strdisplaywidth(items[j].code))
				end
				j = j + 1
			end
			for k = i, j - 1 do
				local it = items[k]
				if it.comment then
					local pad = col - vim.fn.strdisplaywidth(it.code) + 2
					it.code = it.code .. string.rep(" ", pad) .. it.comment
				end
			end
			i = j
		else
			i = i + 1
		end
	end

	for n, it in ipairs(items) do
		if it.code then
			lines[n] = it.code
		elseif it.comment then
			lines[n] = (it.indented and "\t" or "") .. it.comment   -- linha só de comentário
		else
			lines[n] = ""
		end
	end
end

vim.api.nvim_create_user_command("Org", function(o)
	if not vim.bo.modifiable or vim.bo.readonly then
		return vim.notify("Org: este buffer não pode ser editado", vim.log.levels.WARN)
	end
	local l1, l2 = o.line1, o.line2
	local buf = 0
	local view = vim.fn.winsaveview()
	local before = vim.api.nvim_buf_get_lines(buf, l1 - 1, l2, false)
	vim.bo.expandtab = false

	local ft = vim.bo.filetype
	local marker = ASM_COMMENT[ft]
	-- Assembly não passa pelo "=": reindentar empurraria os rótulos.
	local has_rules = not marker and (vim.bo.indentexpr ~= "" or vim.bo.cindent or vim.bo.lisp)
	if has_rules then
		vim.cmd(("silent keepjumps normal! %dGV%dG="):format(l1, l2))
	end

	local lines = vim.api.nvim_buf_get_lines(buf, l1 - 1, l2, false)
	if marker then
		asm_layout(lines, marker)
	else
		tabify(lines, vim.bo.tabstop, has_rules)
		if C_LIKE[ft] then
			glue_keywords(lines)
		end
		-- No Markdown, dois espaços no fim são quebra de linha: ficam.
		if ft ~= "markdown" then
			for i, line in ipairs(lines) do
				lines[i] = line:gsub("%s+$", "")
			end
		end
	end

	-- Grava uma vez só, e só se algo mudou depois do "=".
	local current = vim.api.nvim_buf_get_lines(buf, l1 - 1, l2, false)
	if not vim.deep_equal(lines, current) then
		vim.api.nvim_buf_set_lines(buf, l1 - 1, l2, false, lines)
	end
	vim.fn.winrestview(view)

	local changed = 0
	for i, line in ipairs(lines) do
		if line ~= before[i] then changed = changed + 1 end
	end
	local where = o.range > 0 and (" (linhas %d–%d)"):format(l1, l2) or ""
	vim.notify(changed == 0 and ("Org: nada a mudar" .. where)
		or ("Org: %d %s alterada%s%s"):format(changed, changed == 1 and "linha" or "linhas",
			changed == 1 and "" or "s", where))
end, { range = "%", desc = "Organiza os espaços das linhas (arquivo ou seleção)" })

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

-- O valgrind precisa dos símbolos do ld.so; no glibc do CachyOS eles não vêm e ele
-- nem inicia. Testa uma vez; sem ele, o :Memoria usa o sanitizer de endereço.
local valgrind_works
local function valgrind_ok()
	if valgrind_works == nil then
		valgrind_works = has("valgrind") and vim.system({ "valgrind", "-q", "/usr/bin/true" }):wait().code == 0
	end
	return valgrind_works
end

-- Projetos com vários arquivos (main.c + b.c): o programa é o arquivo com main mais
-- os fontes que ele usa de verdade: #include "b.h" traz o b.c da mesma pasta (e o que
-- o b.c e o b.h incluem, em cadeia). Exercícios soltos na mesma pasta ficam de fora.
local SOURCE_EXT = { c = { c = true }, cpp = { cpp = true, cc = true, cxx = true } }

local function defines_main(path)
	local text = table.concat(box_lines(path), "\n")
	text = text:gsub("/%*.-%*/", " "):gsub("//[^\n]*", " ")
	return text:match("%f[%w_]main%s*%b()%s*{") ~= nil
end

local function tails(files)
	return table.concat(vim.tbl_map(function(f) return vim.fn.fnamemodify(f, ":t") end, files), ", ")
end

-- O arquivo com main e os fontes ligados a ele pelos #include "...".
local function linked_sources(main, exts)
	local list, seen, headers, queue = { main }, { [main] = true }, {}, { main }
	while #queue > 0 do
		local f = table.remove(queue, 1)
		local text = table.concat(box_lines(f), "\n")
		for inc in text:gmatch('#%s*include%s*"([^"]+)"') do
			local h = vim.fs.normalize(vim.fn.fnamemodify(f, ":h") .. "/" .. inc)
			if not headers[h] and vim.fn.filereadable(h) == 1 then
				headers[h] = true
				table.insert(queue, h)
				local root = h:match("^(.*)%.[^./]+$")
				for ext in pairs(exts) do
					local src = root and (root .. "." .. ext)
					if src and not seen[src] and vim.fn.filereadable(src) == 1 then
						seen[src] = true
						table.insert(list, src)
						table.insert(queue, src)
					end
				end
			end
		end
	end
	return list
end

-- O arquivo com main e os fontes a compilar; ou nil e um motivo.
local function c_sources(file, ft)
	local exts = SOURCE_EXT[ft]
	if defines_main(file) then return file, linked_sources(file, exts), {} end
	-- Sem main (ex.: b.c): roda o arquivo da pasta com main que usa este.
	local dir, users, mains = vim.fn.fnamemodify(file, ":h"), {}, 0
	for entry, kind in vim.fs.dir(dir) do
		local ext = entry:match("%.([^.]+)$")
		local path = dir .. "/" .. entry
		if kind == "file" and ext and exts[ext] and path ~= file and defines_main(path) then
			mains = mains + 1
			local sources = linked_sources(path, exts)
			if vim.tbl_contains(sources, file) then table.insert(users, { path, sources }) end
		end
	end
	if #users == 1 then return users[1][1], users[1][2], {} end
	if #users > 1 then
		table.sort(users, function(a, b) return a[1] < b[1] end)
		return nil, "mais de um arquivo com main usa este (" ..
			tails(vim.tbl_map(function(u) return u[1] end, users)) .. "): abra o que quer rodar e aperte Ctrl+R"
	end
	if mains > 0 then
		local h = vim.fn.fnamemodify(file, ":t:r") .. (ft == "c" and ".h" or ".hpp/.h")
		return nil, "nenhum arquivo com main usa este (falta o #include \"" .. h .. "\" no main?)"
	end
	return file, { file }, {}   -- pasta sem main: compila só ele (o ligador avisa da falta do main)
end

-- Passos (comandos em sequência) para o arquivo atual, ou nil e um motivo.
-- mode "mem" (:Memoria): compila sem otimização e roda no valgrind (ou com o sanitizer).
-- Em C/C++ o terceiro valor diz qual arquivo tem o main e o que ficou de fora.
local function steps_for(file, buf, mode)
	local ft, bin = vim.bo[buf].filetype, build .. "/" .. vim.fn.fnamemodify(file, ":t:r")
	local text = table.concat(vim.api.nvim_buf_get_lines(buf, 0, -1, false), "\n")
	if mode == "mem" and ft ~= "c" and ft ~= "cpp" then
		return nil, ":Memoria é para C e C++"
	end
	if ft == "c" or ft == "cpp" then
		local target, sources, skipped = c_sources(file, ft)
		if not target then return nil, sources end
		bin = build .. "/" .. vim.fn.fnamemodify(target, ":t:r") .. (mode == "mem" and "-mem" or "")
		local cc
		if ft == "c" then
			cc = { "gcc", "-std=c23", "-Wall", "-Wextra", "-g" }
		else
			cc = { "g++", "-std=c++20", "-Wall", "-Wextra", "-Wshadow", "-g" }
		end
		local valgrind = mode == "mem" and valgrind_ok()
		if mode == "mem" then
			table.insert(cc, "-O0")
			-- Sem valgrind, o sanitizer de endereço faz o mesmo papel (vazamento incluído).
			if not valgrind then vim.list_extend(cc, { "-fsanitize=address,undefined", "-fno-omit-frame-pointer" }) end
		elseif ft == "cpp" then
			-- Sanitizers acusam overflow de int e acesso fora da memória em tempo de execução.
			vim.list_extend(cc, { "-O2", "-fsanitize=address,undefined" })
		end
		vim.list_extend(cc, sources)
		vim.list_extend(cc, { "-o", bin })
		if ft == "c" then table.insert(cc, "-lm") end
		local exe = valgrind and { "valgrind", "-q", "--leak-check=full", "--show-leak-kinds=definite,indirect",
			"--track-origins=yes", "--error-exitcode=99", bin } or { bin }
		return { cc, exe }, nil, { target = target, sources = sources, skipped = skipped }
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
			wrap = true, list = false, cursorline = false, winfixwidth = true, statuscolumn = "", foldcolumn = "0" }) do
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
-- :Memoria: erro de memória sai com 99, para não confundir com o código do programa.
local MEMORY_ENV = { UBSAN_OPTIONS = "halt_on_error=1:print_stacktrace=1:exitcode=99",
	ASAN_OPTIONS = "detect_leaks=1:exitcode=99:print_legend=0",
	-- Vazamento sai com 0: com outro código o programa morre antes de imprimir a saída
	-- guardada no buffer do printf. O vazamento é reconhecido pela mensagem.
	LSAN_OPTIONS = "exitcode=0" }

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

-- Erros e avisos da compilação viram marcações no código (sinal e mensagem no fim
-- da linha, contados na barra de baixo) e uma lista que o Alt+E percorre.
local build_ns = vim.api.nvim_create_namespace("rice-build")
-- O ● na lateral fica sempre; a mensagem no fim da linha e o sublinhado só com Alt+E.
local function build_marks(show)
	vim.diagnostic.config({ virtual_text = show and { spacing = 2, prefix = "●" } or false,
		underline = show, signs = true, severity_sort = true }, build_ns)
end
build_marks(false)
local build_errors = { index = 0 }
-- Lista dos erros (Alt+E) embaixo do código; visible = mensagens no código ligadas.
-- Começa desligado: compilar só deixa o ● na lateral, e o Alt+E mostra o resto.
local errlist = { buf = nil, win = nil, visible = false }
local errlist_render   -- definida mais abaixo; build_diagnostics a chama

-- O gcc não tem tradução para pt_BR: as mensagens mais comuns são traduzidas aqui,
-- no painel e nas marcações do código. O que está entre ‘ ’ (código) fica igual;
-- mensagem sem tradução continua em inglês. Ordem importa: as específicas antes.
local GCC_PT = {
	{ "‘(.-)’ undeclared %(first use in this function%)", "‘%1’ não foi declarado (primeiro uso nesta função)" },
	{ "‘(.-)’ undeclared here %(not in a function%)", "‘%1’ não foi declarado (fora de função)" },
	{ "‘(.-)’ was not declared in this scope", "‘%1’ não foi declarado neste escopo" },
	{ "unknown type name ‘(.-)’", "tipo desconhecido ‘%1’" },
	{ "‘(.-)’ does not name a type", "‘%1’ não é um tipo" },
	{ "implicit declaration of function ‘(.-)’", "função ‘%1’ usada sem declaração (falta o #include ou o protótipo no .h?)" },
	{ "unused variable ‘(.-)’", "variável ‘%1’ não é usada" },
	{ "unused parameter ‘(.-)’", "parâmetro ‘%1’ não é usado" },
	{ "variable ‘(.-)’ set but not used", "variável ‘%1’ recebe valor mas nunca é lida" },
	{ "‘(.-)’ defined but not used", "‘%1’ foi definida mas não é usada" },
	{ "‘(.-)’ is used uninitialized", "‘%1’ é usada sem valor inicial" },
	{ "‘(.-)’ may be used uninitialized", "‘%1’ pode ser usada sem valor inicial" },
	{ "control reaches end of non%-void function", "a função pode chegar ao fim sem return (ela devolve um valor)" },
	{ "no return statement in function returning non%-void", "falta o return (a função devolve um valor)" },
	{ "‘return’ with a value, in function returning void", "return com valor numa função void" },
	{ "‘return’ with no value, in function returning non%-void", "return sem valor numa função que devolve valor" },
	{ "no matching function for call to ‘(.*)’", "nenhuma versão da função serve para a chamada ‘%1’" },
	{ "no match for ‘operator(.-)’", "o operador ‘%1’ não existe para estes tipos" },
	{ "%(operand types are ", "(tipos: " },
	{ "%(operand type is ", "(tipo: " },
	{ "invalid operands to binary (%S+) %(have ‘(.-)’ and ‘(.-)’%)", "o operador %1 não serve para ‘%2’ e ‘%3’" },
	{ "this ‘(.-)’ clause does not guard%.%.%.", "este ‘%1’ não protege a linha de baixo (faltam as { }?)" },
	{ "suggest parentheses around assignment used as truth value", "atribuição usada como condição: quis dizer == ? (ou ponha parênteses)" },
	{ "comparison of integer expressions of different signedness: ‘(.-)’ and ‘(.-)’", "comparação entre inteiro com sinal e sem sinal: ‘%1’ e ‘%2’" },
	{ "format ‘(.-)’ expects argument of type ‘(.-)’, but argument (%d+) has type ‘(.-)’", "o formato ‘%1’ espera ‘%2’, mas o argumento %3 é ‘%4’" },
	{ "format ‘(.-)’ expects a matching ‘(.-)’ argument", "o formato ‘%1’ espera um argumento ‘%2’ que não foi passado" },
	{ "too few arguments to function ‘(.-)’", "poucos argumentos para a função ‘%1’" },
	{ "too many arguments to function ‘(.-)’", "argumentos demais para a função ‘%1’" },
	{ "conflicting types for ‘(.-)’", "tipos diferentes para ‘%1’ (o protótipo e a função não batem? :Prototipos corrige)" },
	{ "redefinition of ‘(.-)’", "‘%1’ foi definido duas vezes" },
	{ "redeclaration of ‘(.-)’", "‘%1’ foi declarado duas vezes" },
	{ "‘(.-)’ redeclared as different kind of symbol", "‘%1’ foi declarado de novo como outra coisa" },
	{ "passing argument (%d+) of ‘(.-)’ makes integer from pointer without a cast", "argumento %1 de ‘%2’: passou um ponteiro onde ela espera um número" },
	{ "passing argument (%d+) of ‘(.-)’ makes pointer from integer without a cast", "argumento %1 de ‘%2’: passou um número onde ela espera um ponteiro (faltou o &?)" },
	{ "passing argument (%d+) of ‘(.-)’ from incompatible pointer type", "argumento %1 de ‘%2’: tipo de ponteiro incompatível" },
	{ "incompatible types when assigning to type ‘(.-)’ from type ‘(.-)’", "tipos incompatíveis: atribuindo ‘%2’ a ‘%1’" },
	{ "assignment to ‘(.-)’ from incompatible pointer type ‘(.-)’", "atribuindo ‘%2’ a ‘%1’: tipo de ponteiro incompatível" },
	{ "invalid conversion from ‘(.-)’ to ‘(.-)’", "conversão inválida de ‘%1’ para ‘%2’" },
	{ "cannot convert ‘(.-)’ to ‘(.-)’", "não dá para converter ‘%1’ em ‘%2’" },
	{ "lvalue required as left operand of assignment", "o lado esquerdo do = precisa ser uma variável" },
	{ "subscripted value is neither array nor pointer nor vector", "usou [ ] em algo que não é vetor nem ponteiro" },
	{ "request for member ‘(.-)’ in something not a structure or union", "‘.%1’ em algo que não é struct (é ponteiro? use ->)" },
	{ "‘(.-)’ has no member named ‘(.-)’", "‘%1’ não tem o campo ‘%2’" },
	{ "array subscript (%S+) is above array bounds of ‘(.-)’", "o índice %1 passa do fim do vetor ‘%2’" },
	{ "array subscript (%S+) is below array bounds of ‘(.-)’", "o índice %1 fica antes do começo do vetor ‘%2’" },
	{ "missing terminating (%S) character", "faltou fechar o %1" },
	{ "stray ‘(.-)’ in program", "caractere ‘%1’ solto no código" },
	{ "statement has no effect", "esta linha não faz nada" },
	{ "division by zero", "divisão por zero" },
	{ "each undeclared identifier is reported only once for each function it appears in",
		"cada nome não declarado só é avisado uma vez por função" },
	{ "expected declaration or statement at end of input", "o arquivo acabou com alguma { aberta" },
	{ "expected ‘(.-)’ at end of input", "o arquivo acabou: esperava ‘%1’" },
	{ "expected (.-) before (.*)", "esperava %1 antes de %2" },
	{ "expected (.*)", "esperava %1" },
	{ "’ and ‘", "’ e ‘" },
	{ "’ or ‘", "’ ou ‘" },
	{ "’ token", "’" },
	{ "; did you mean ‘(.-)’%?", "; quis dizer ‘%1’?" },
	{ ": No such file or directory", ": arquivo não encontrado" },
	-- Cabeçalhos das linhas do gcc.
	{ "^(.-:%d+:%d+: )fatal error: ", "%1erro fatal: " },
	{ "^(.-:%d+:%d+: )error: ", "%1erro: " },
	{ "^(.-:%d+:%d+: )warning: ", "%1aviso: " },
	{ "^(.-:%d+:%d+: )note: ", "%1nota: " },
	{ "^(.-: )In function ‘(.-)’:$", "%1Na função ‘%2’:" },
	{ "^(.-: )In member function ‘(.-)’:$", "%1No método ‘%2’:" },
	{ "^(.-: )At top level:$", "%1Fora das funções:" },
	{ "^In file included from ", "No arquivo incluído de " },
	{ "^compilation terminated%.", "compilação interrompida." },
}

-- Palavras soltas que sobram dos "expected ...": só fora das ‘ ’, para não trocar
-- o nome de uma variável que se chame "expression".
local GCC_PT_WORDS = {
	{ "primary%-expression", "uma expressão" },
	{ "%f[%w]expression%f[%W]", "uma expressão" },
	{ "%f[%w]unqualified%-id%f[%W]", "um nome" },
	{ "%f[%w]identifier%f[%W]", "um nome" },
	{ "declaration specifiers", "um tipo" },
	{ "%f[%w]initializer%f[%W]", "um valor inicial" },
}

local function gcc_pt(line)
	-- Linhas que mostram o código ("   12 | int x;", "  +++ |+#include") ficam como estão.
	if line:match("^%s*[%d+]*%s*|") then return line end
	for _, t in ipairs(GCC_PT) do
		line = line:gsub(t[1], t[2])
	end
	local quoted = {}
	line = line:gsub("‘.-’", function(q)
		table.insert(quoted, q)
		return "\0" .. #quoted .. "\0"
	end)
	for _, t in ipairs(GCC_PT_WORDS) do
		line = line:gsub(t[1], t[2])
	end
	return (line:gsub("%z(%d+)%z", function(n) return quoted[tonumber(n)] end))
end

local function build_diagnostics(lines, cwd)
	vim.diagnostic.reset(build_ns)
	local by_buf, items = {}, {}
	local S = vim.diagnostic.severity
	for _, line in ipairs(lines) do
		-- gcc: arq:linha:col: error: msg   nasm: arq:linha: error: msg (em inglês ou português)
		local path, lnum, col, kind, msg = line:match("^(.-):(%d+):(%d+): ([%a ]-): (.*)$")
		if not path then path, lnum, kind, msg = line:match("^(.-):(%d+): ([%a ]-): (.*)$") end
		kind = kind and kind:lower() or ""
		local sev = (kind:find("err") and S.ERROR) or ((kind:find("warn") or kind:find("aviso")) and S.WARN) or nil
		if sev and path ~= "" then
			if path:sub(1, 1) ~= "/" then path = cwd .. "/" .. path end
			path = vim.fs.normalize(path)
			local b = vim.fn.bufadd(path)
			by_buf[b] = by_buf[b] or {}
			table.insert(by_buf[b], { lnum = tonumber(lnum) - 1, col = math.max(0, (tonumber(col) or 1) - 1),
				severity = sev, message = msg, source = "compilador" })
			table.insert(items, { filename = path, lnum = tonumber(lnum), col = tonumber(col) or 1,
				type = sev == S.ERROR and "E" or "W", text = msg })
		end
	end
	for b, list in pairs(by_buf) do vim.diagnostic.set(build_ns, b, list) end
	vim.fn.setqflist({}, "r", { title = "Ctrl+R", items = items })
	build_errors.index = 0
	-- Ligados ou desligados com Alt+E, continuam assim na próxima compilação.
	build_marks(errlist.visible)
	errlist_render()
	return #items
end

local function code_window()
	if run.code_win and vim.api.nvim_win_is_valid(run.code_win) then return run.code_win end
	return vim.api.nvim_get_current_win()
end

-- Vai ao erro número i da lista, na janela do código.
local function goto_error(i)
	local items = vim.fn.getqflist()
	local item = items[i]
	if not item then return end
	build_errors.index = i
	vim.api.nvim_set_current_win(code_window())
	vim.cmd("silent cc " .. i)
	vim.api.nvim_echo({ { string.format("(%d/%d) %s", i, #items, item.text),
		item.type == "E" and "DiagnosticError" or "DiagnosticWarn" } }, false, {})
	if errlist.win and vim.api.nvim_win_is_valid(errlist.win) then
		vim.api.nvim_win_set_cursor(errlist.win, { i, 0 })
	end
end

-- Alt+Shift+E: próximo erro da última compilação (dá a volta).
local function jump_error(dir)
	local n = #vim.fn.getqflist()
	if n == 0 then return vim.notify("A última compilação não deixou erros nem avisos") end
	goto_error(dir > 0 and (build_errors.index % n + 1) or ((build_errors.index - 2) % n + 1))
end

local errlist_ns = vim.api.nvim_create_namespace("rice-errlist")

-- Uma linha por erro: "b.c:11  erro   ‘x’ não foi declarado ...".
errlist_render = function()
	if not (errlist.buf and vim.api.nvim_buf_is_valid(errlist.buf)) then return end
	local items, lines = vim.fn.getqflist(), {}
	for _, it in ipairs(items) do
		local name = vim.fn.fnamemodify(vim.fn.bufname(it.bufnr), ":t")
		table.insert(lines, string.format("%s:%d  %s  %s", name, it.lnum, it.type == "E" and "erro " or "aviso", it.text))
	end
	if #lines == 0 then lines = { "sem erros nem avisos na última compilação" } end
	vim.bo[errlist.buf].modifiable = true
	vim.api.nvim_buf_set_lines(errlist.buf, 0, -1, false, lines)
	vim.bo[errlist.buf].modifiable = false
	vim.api.nvim_buf_clear_namespace(errlist.buf, errlist_ns, 0, -1)
	for i, it in ipairs(items) do
		local where = #lines[i]:match("^%S+")
		vim.api.nvim_buf_set_extmark(errlist.buf, errlist_ns, i - 1, 0, { end_col = where, hl_group = "Directory" })
		vim.api.nvim_buf_set_extmark(errlist.buf, errlist_ns, i - 1, where + 2,
			{ end_col = where + 7, hl_group = it.type == "E" and "DiagnosticError" or "DiagnosticWarn" })
	end
	if #items == 0 then
		vim.api.nvim_buf_set_extmark(errlist.buf, errlist_ns, 0, 0, { end_col = #lines[1], hl_group = "Comment" })
	end
	if errlist.win and vim.api.nvim_win_is_valid(errlist.win) then
		vim.api.nvim_win_set_height(errlist.win, math.max(2, math.min(#lines, 8)))
	end
end

local function errlist_close()
	if errlist.win and vim.api.nvim_win_is_valid(errlist.win) then
		quietly(function() vim.api.nvim_win_close(errlist.win, true) end)
	end
	errlist.win = nil
end

local toggle_errors   -- q dentro da lista também desliga

local function errlist_open()
	if not (errlist.buf and vim.api.nvim_buf_is_valid(errlist.buf)) then
		errlist.buf = vim.api.nvim_create_buf(false, true)
		vim.bo[errlist.buf].bufhidden = "hide"
		vim.api.nvim_buf_set_name(errlist.buf, "[erros]")
		local function pick() goto_error(vim.fn.line(".")) end
		vim.keymap.set("n", "<CR>", pick, { buffer = errlist.buf, desc = "Ir para o erro" })
		vim.keymap.set("n", "<2-LeftMouse>", pick, { buffer = errlist.buf, desc = "Ir para o erro" })
		vim.keymap.set("n", "q", function() toggle_errors() end, { buffer = errlist.buf, desc = "Esconder os erros" })
	end
	if not (errlist.win and vim.api.nvim_win_is_valid(errlist.win)) then
		local back = vim.api.nvim_get_current_win()
		quietly(function()
			vim.api.nvim_set_current_win(code_window())
			vim.cmd("noautocmd belowright split")
			errlist.win = vim.api.nvim_get_current_win()
			vim.api.nvim_win_set_buf(errlist.win, errlist.buf)
			for option, value in pairs({ number = false, relativenumber = false, signcolumn = "no", wrap = false,
				list = false, statuscolumn = "", foldcolumn = "0", winfixheight = true, cursorline = true }) do
				vim.wo[errlist.win][option] = value
			end
			vim.wo[errlist.win].winbar = " erros  (Enter ou duplo clique vai até a linha, q ou Alt+E esconde)"
			vim.api.nvim_set_current_win(back)
		end)
	end
	errlist_render()
end

-- Alt+E: liga (lista embaixo do código + marcações) ou desliga (fecha e esconde).
toggle_errors = function()
	if errlist.win and vim.api.nvim_win_is_valid(errlist.win) then
		local was_here = vim.api.nvim_get_current_win() == errlist.win
		errlist_close()
		errlist.visible = false
		build_marks(false)
		if was_here then vim.api.nvim_set_current_win(code_window()) end
		vim.api.nvim_echo({ { "Erros escondidos: fica só o ● na lateral (Alt+E mostra de novo)", "Comment" } }, false, {})
	else
		errlist.visible = true
		build_marks(true)
		errlist_open()
	end
end

map({ "n", "i", "x" }, "<A-e>", function() toggle_errors() end, { desc = "Mostrar / esconder os erros da compilação" })
map({ "n", "i", "x" }, "<A-E>", function() jump_error(1) end, { desc = "Ir para o próximo erro" })

local function run_file(mode)
	if type(mode) ~= "string" then mode = nil end
	local file, buf = saved_code()
	if not file then return end
	local root = board_root(file, buf)
	if root then
		if mode then return vim.notify(":Memoria não vale para projetos de placa", vim.log.levels.WARN) end
		return run_board(root, "upload")
	end
	local steps, reason, info = steps_for(file, buf, mode)
	if info then
		-- Vários arquivos: tudo salvo, e as caixas e testes são os do arquivo com main.
		if #info.sources > 1 then vim.cmd("silent! wall") end
		file = info.target
	end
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
	if mode == "mem" then
		-- Memória: uma execução só, com o primeiro caso da caixa de entrada.
		tests, mismatch = {}, nil
	end
	local stdin = #tests == 0 and input_text(file) or nil
	if mode == "mem" and ins[1] then stdin = table.concat(ins[1], "\n") .. "\n" end
	run.gen = (run.gen or 0) + 1
	local gen = run.gen
	if run.job then vim.fn.jobstop(run.job) end
	panel()
	if not steps then return write({ "[ !! ] " .. reason }, "WarningMsg") end
	vim.fn.mkdir(build, "p")
	local started = vim.uv.hrtime()
	if mode == "mem" then
		write({ valgrind_ok() and "< memória: valgrind (vazamentos, acesso fora do vetor, variável sem valor)"
			or "< memória: sanitizer de endereço (vazamentos e acesso fora do vetor; o valgrind não funciona aqui)" }, "Comment")
	end
	if info and #info.skipped > 0 then
		write({ "< fora: " .. tails(info.skipped) .. " (cada um tem o próprio main)" }, "Comment")
	end
	if #tests > 0 then
		write({ string.format("< testes: %s .. %s", tests[1].label, tests[#tests].label) }, "Comment")
		if mismatch then write({ mismatch }, "WarningMsg") end
	elseif stdin then
		-- Mostra o que vai para o programa; strtrans deixa caracteres invisíveis à vista.
		local lines = vim.split(stdin, "\n", { trimempty = true })
		local shown = vim.fn.strtrans(lines[1] or ""):sub(1, 40)
		write({ string.format("< entrada: %s%s", shown, #lines > 1 and string.format("  (+%d linhas)", #lines - 1) or "") }, "Comment")
	end

	local leaked = false   -- :Memoria: o sanitizer avisou de vazamento
	local function step(index)
		local cmd = steps[index]
		-- Mostra só os nomes dos arquivos; o caminho completo não cabe no painel.
		local shown = vim.tbl_map(function(arg)
			return arg:sub(1, 1) == "/" and vim.fn.fnamemodify(arg, ":t") or arg
		end, cmd)
		write({ "$ " .. table.concat(shown, " ") }, "Comment")
		local compiling = index < #steps
		local collected = {}
		local function output(_, data)
			if data then
				if data[#data] == "" then table.remove(data) end
				if mode == "mem" then
					-- O valgrind põe "==1234== " em toda linha e o sanitizer despeja o mapa da
					-- memória e a BuildId de cada biblioteca: só atrapalham a leitura.
					data = vim.tbl_filter(function(l)
						return not (l:match("^=?>?%s*0x%x+: ") or l:match("^Shadow bytes around") or l:match("^=+$"))
					end, vim.tbl_map(function(l)
						return (l:gsub("^==%d+== ?", ""):gsub(" %(BuildId: %x+%)", ""))
					end, data))
					for _, l in ipairs(data) do
						if l:match("LeakSanitizer: detected memory leaks") then leaked = true end
					end
				end
				if compiling then
					data = vim.tbl_map(gcc_pt, data)
					vim.list_extend(collected, data)
				end
				if #data > 0 then write(data) end
			end
		end
		run.job = vim.fn.jobstart(cmd, {
			cwd = vim.fn.fnamemodify(file, ":h"),
			env = mode == "mem" and MEMORY_ENV or SANITIZER_ENV,
			on_stdout = output,
			on_stderr = output,
			on_exit = function(_, code)
				if run.gen ~= gen then return end
				run.job = nil
				if compiling then
					local n = build_diagnostics(collected, vim.fn.fnamemodify(file, ":h"))
					if code ~= 0 and n > 0 then
						write({ errlist.visible and "  Alt+Shift+E vai para o próximo erro; Alt+E esconde"
							or "  Alt+E mostra os erros no código; Alt+Shift+E vai para o próximo" }, "Comment")
					end
				end
				if code == 0 and index < #steps then
					if index + 1 == #steps and #tests > 0 then return run_tests(steps[#steps], file, tests, gen) end
					return step(index + 1)
				end
				local ms = (vim.uv.hrtime() - started) / 1e6
				if mode == "mem" and not compiling then
					-- 99 = o valgrind/sanitizer achou erro; outro código diferente de 0 é do programa.
					local text = (code == 99 or leaked) and "[ FAIL ] erros de memória: veja acima (arquivo:linha em cada um)"
						or string.format("[ %s ] sem erros de memória; saiu com %d em %.2f s", code == 0 and "OK" or "FAIL", code, ms / 1000)
					return write({ "", text }, (code == 0 and not leaked) and "DiagnosticOk" or "DiagnosticError")
				end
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
	vim.wo[run.input_win].statuscolumn = ""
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
-- 10b. Ferramentas de C/C++ e Assembly
-- -----------------------------------------------------------------------------
-- :Alterna (Alt+H) troca .c <-> .h; :Prototipos atualiza o .h pelas funções do .c;
-- :Asm mostra o Assembly que o gcc gera; :Memoria roda no valgrind; :Caso salva as
-- caixas como a1.in/a1.out; arquivo novo já abre com um modelo.

local function readable(path) return vim.fn.filereadable(path) == 1 or find_buf(path) ~= -1 end

-- O par de um arquivo (b.c -> b.h); o segundo valor diz se ele já existe.
local PAIRS = { c = { "h" }, h = { "c", "cpp" }, cpp = { "hpp", "h", "hh" }, cc = { "hpp", "h", "hh" },
	cxx = { "hpp", "h", "hh" }, hpp = { "cpp", "cc", "cxx" }, hh = { "cpp", "cc", "cxx" } }

local function pair_of(file)
	local root, ext = file:match("^(.*)%.([^./]+)$")
	local list = root and PAIRS[ext]
	if not list then return nil end
	for _, e in ipairs(list) do
		if readable(root .. "." .. e) then return root .. "." .. e, true end
	end
	return root .. "." .. list[1], false
end

local function alternate()
	local file = code_file()
	if not file then return end
	local other, exists = pair_of(file)
	if not other then return vim.notify("Alterna: só para .c/.cpp e .h/.hpp", vim.log.levels.WARN) end
	if not exists and vim.fn.confirm("Criar " .. vim.fn.fnamemodify(other, ":t") .. "?", "&Sim\n&Não", 1) ~= 1 then
		return
	end
	if run.code_win and vim.api.nvim_win_is_valid(run.code_win) then vim.api.nvim_set_current_win(run.code_win) end
	vim.cmd.edit(vim.fn.fnameescape(other))
end

vim.api.nvim_create_user_command("Alterna", alternate, { desc = "Troca entre o .c e o .h" })
map({ "n", "i", "x" }, "<A-h>", alternate, { desc = "Trocar entre .c e .h (:Alterna)" })

-- ---- :Prototipos -------------------------------------------------------------
-- Lê as funções do .c pelo treesitter e deixa o .h igual: corrige assinaturas que
-- mudaram e acrescenta as que faltam antes do #endif. Nunca apaga declaração.
local function ts_root(buf)
	local parser = vim.treesitter.get_parser(buf, "c", { error = false })
	return parser and parser:parse()[1]:root() or nil
end

-- Nome da função num declarador (atravessa ponteiros: int *f(void)).
local function func_name(node, buf)
	while node do
		if node:type() == "function_declarator" then
			local id = node:field("declarator")[1]
			return id and id:type() == "identifier" and vim.treesitter.get_node_text(id, buf) or nil
		end
		node = node:field("declarator")[1]
	end
end

local function oneline(text)
	return (text:gsub("%s+", " "):gsub("%( ", "("):gsub(" %)", ")"):gsub("^ ", ""):gsub(" $", ""))
end

-- Percorre o arquivo e os blocos #if/#ifdef (a guarda do .h é um deles).
local function each_top(node, fn)
	for child in node:iter_children() do
		local t = child:type()
		if t:match("^preproc_if") or t == "preproc_else" or t == "preproc_elif" or t == "linkage_specification"
			or t == "declaration_list" then
			each_top(child, fn)
		else
			fn(child, t)
		end
	end
end

local function c_definitions(buf)
	local root, list = ts_root(buf), {}
	if not root then return nil end
	each_top(root, function(node, t)
		if t ~= "function_definition" then return end
		for c in node:iter_children() do
			if c:type() == "storage_class_specifier" and vim.treesitter.get_node_text(c, buf) == "static" then return end
		end
		local name = func_name(node:field("declarator")[1], buf)
		local body = node:field("body")[1]
		if not name or name == "main" or not body then return end
		local sr, sc = node:start()
		local br, bc = body:start()
		local text = table.concat(vim.api.nvim_buf_get_text(buf, sr, sc, br, bc, {}), " ")
		table.insert(list, { name = name, sig = oneline(text) .. ";" })
	end)
	return list
end

local function header_declarations(buf)
	local root, decls = ts_root(buf), {}
	if not root then return decls end
	each_top(root, function(node, t)
		if t ~= "declaration" then return end
		local name = func_name(node:field("declarator")[1], buf)
		if name then
			local sr, sc, er, ec = node:range()
			decls[name] = { sr = sr, sc = sc, er = er, ec = ec, text = oneline(vim.treesitter.get_node_text(node, buf)) }
		end
	end)
	return decls
end

local function load_buf(path)
	local buf = find_buf(path)
	if buf == -1 then buf = vim.fn.bufadd(path) end
	vim.fn.bufload(buf)
	return buf
end

vim.api.nvim_create_user_command("Prototipos", function()
	local file = code_file()
	if not file then return end
	local ext = file:match("%.([^./]+)$")
	if ext ~= "c" and ext ~= "h" then
		return vim.notify("Prototipos: só para C (.c/.h); C++ não tem parser do treesitter aqui", vim.log.levels.WARN)
	end
	local root = file:sub(1, -#ext - 2)
	local cfile, hfile = root .. ".c", root .. ".h"
	if not readable(cfile) then return vim.notify("Prototipos: não achei " .. vim.fn.fnamemodify(cfile, ":t"), vim.log.levels.WARN) end
	if not readable(hfile) then
		return vim.notify("Prototipos: " .. vim.fn.fnamemodify(hfile, ":t") .. " não existe; crie com Alt+H", vim.log.levels.WARN)
	end
	local cbuf, hbuf = load_buf(cfile), load_buf(hfile)
	local defs = c_definitions(cbuf)
	if not defs then return vim.notify("Prototipos: falta o parser de C do treesitter", vim.log.levels.WARN) end
	local decls = header_declarations(hbuf)

	local changes, added, seen = {}, {}, {}
	for _, d in ipairs(defs) do
		seen[d.name] = true
		local old = decls[d.name]
		if not old then
			table.insert(added, d.sig)
		elseif old.text ~= d.sig then
			table.insert(changes, { old = old, sig = d.sig, name = d.name })
		end
	end
	local orphans = {}
	for name in pairs(decls) do
		if not seen[name] then table.insert(orphans, name) end
	end
	table.sort(orphans)

	-- As novas entram antes do último #endif (a guarda), separadas por linha em branco.
	if #added > 0 then
		local lines = vim.api.nvim_buf_get_lines(hbuf, 0, -1, false)
		local at = #lines
		for i = #lines, 1, -1 do
			if lines[i]:match("^%s*#%s*endif") then at = i - 1 break end
		end
		local block = vim.list_extend({}, added)
		if at > 0 and lines[at]:match("%S") then table.insert(block, 1, "") end
		if at < #lines then table.insert(block, "") end
		vim.api.nvim_buf_set_lines(hbuf, at, at, false, block)
	end
	-- Trocas de baixo para cima, para as posições de cima continuarem valendo.
	table.sort(changes, function(a, b) return a.old.sr > b.old.sr end)
	for _, c in ipairs(changes) do
		vim.api.nvim_buf_set_text(hbuf, c.old.sr, c.old.sc, c.old.er, c.old.ec, { c.sig })
	end
	if #added + #changes > 0 then
		vim.api.nvim_buf_call(hbuf, function() vim.cmd("silent update") end)
	end

	local msg = {}
	if #changes > 0 then
		table.insert(msg, #changes .. " atualizada" .. (#changes > 1 and "s" or "") .. " (" ..
			table.concat(vim.tbl_map(function(c) return c.name end, changes), ", ") .. ")")
	end
	if #added > 0 then table.insert(msg, #added .. " nova" .. (#added > 1 and "s" or "")) end
	if #msg == 0 then table.insert(msg, "nada a mudar") end
	local text = "Prototipos em " .. vim.fn.fnamemodify(hfile, ":t") .. ": " .. table.concat(msg, ", ")
	if #orphans > 0 then
		text = text .. "\nNo .h mas não no .c (talvez em outro arquivo): " .. table.concat(orphans, ", ")
	end
	vim.notify(text)
end, { desc = "Atualiza as declarações do .h pelas funções do .c" })

-- ---- :Asm ----------------------------------------------------------------------
-- Assembly que o gcc gera para o arquivo (sintaxe Intel, a do NASM), numa janela à
-- direita do código. As instruções da linha do cursor ficam destacadas.
-- :Asm usa -O0 (o código mais direto); :Asm 2 usa -O2, para comparar.
local asmv = { buf = nil, win = nil, src = nil, map = {}, level = "0" }
local asm_ns = vim.api.nvim_create_namespace("rice-asm")
local ASM_KEEP = { string = true, ascii = true, asciz = true, long = true, quad = true, byte = true,
	word = true, value = true, zero = true, globl = false }

-- Tira as diretivas que só servem ao montador e guarda de que linha do C veio cada instrução.
local function clean_asm(text, src_tail)
	local files, out, map, cur = {}, {}, {}, nil
	for _, l in ipairs(vim.split(text, "\n")) do
		if l:match("^%s*%.section%s+%.debug") then break end
		-- O gcc novo põe os nomes entre aspas ("soma":, call "malloc"@PLT).
		if not l:match("^%s+%.") then l = l:gsub('"([%w_%.%$]+)"', "%1") end
		local num, rest = l:match("^%s*%.file%s+(%d+)%s+(.*)$")
		if num then
			local name
			for q in rest:gmatch('"([^"]*)"') do name = q end
			files[num] = name and vim.fn.fnamemodify(name, ":t")
		else
			local fnum, line = l:match("^%s*%.loc%s+(%d+)%s+(%d+)")
			if fnum then
				cur = files[fnum] == src_tail and tonumber(line) or nil
			else
				local label = l:match("^([%w_%.%$]+):")
				local directive = l:match("^%s+%.(%w+)")
				if label then
					-- .L2 (destino de salto) e .LC0 (texto) ficam; .LFB0, .LVL1... são internos.
					if not label:match("^%.L") or label:match("^%.L%d+$") or label:match("^%.LC%d+$") then
						if not label:match("^%.") and #out > 0 then table.insert(out, "") end
						table.insert(out, label .. ":")
						cur = nil
					end
				elseif directive then
					if ASM_KEEP[directive] then table.insert(out, l) end
				elseif l:match("^%s+%S") then
					table.insert(out, l)
					map[#out] = cur
				end
			end
		end
	end
	return out, map
end

local function asm_highlight()
	if not (asmv.buf and vim.api.nvim_buf_is_valid(asmv.buf)) then return end
	vim.api.nvim_buf_clear_namespace(asmv.buf, asm_ns, 0, -1)
	if vim.api.nvim_buf_get_name(0) ~= asmv.src then return end
	local lnum, first = vim.fn.line("."), nil
	for i, src_line in pairs(asmv.map) do
		if src_line == lnum then
			vim.api.nvim_buf_set_extmark(asmv.buf, asm_ns, i - 1, 0, { line_hl_group = "Visual" })
			first = first and math.min(first, i) or i
		end
	end
	if first and asmv.win and vim.api.nvim_win_is_valid(asmv.win) then
		vim.api.nvim_win_set_cursor(asmv.win, { first, 0 })
	end
end

local function asm_refresh()
	local src = asmv.src
	local ft = vim.bo[find_buf(src)].filetype
	local cc = ft == "c" and { "gcc", "-std=c23" } or { "g++", "-std=c++20" }
	vim.list_extend(cc, { "-O" .. asmv.level, "-g", "-S", "-masm=intel", "-fno-asynchronous-unwind-tables",
		"-fcf-protection=none", "-o", "-", src })
	vim.system(cc, { text = true, cwd = vim.fn.fnamemodify(src, ":h") }, vim.schedule_wrap(function(out)
		if not (asmv.buf and vim.api.nvim_buf_is_valid(asmv.buf)) then return end
		local lines, map = {}, {}
		if out.code ~= 0 then
			lines = { "; não compilou (Ctrl+R mostra os erros):" }
			for _, l in ipairs(vim.split(out.stderr or "", "\n", { trimempty = true })) do table.insert(lines, "; " .. l) end
		else
			local text = out.stdout or ""
			if ft == "cpp" and has("c++filt") then
				text = vim.system({ "c++filt" }, { stdin = text, text = true }):wait().stdout or text
			end
			lines, map = clean_asm(text, vim.fn.fnamemodify(src, ":t"))
		end
		vim.bo[asmv.buf].modifiable = true
		vim.api.nvim_buf_set_lines(asmv.buf, 0, -1, false, lines)
		vim.bo[asmv.buf].modifiable = false
		asmv.map = map
		if asmv.win and vim.api.nvim_win_is_valid(asmv.win) then
			vim.wo[asmv.win].winbar = string.format(" asm de %s  (-O%s, q fecha)", vim.fn.fnamemodify(src, ":t"), asmv.level)
		end
		local code = vim.fn.bufwinid(find_buf(src))
		if code ~= -1 then vim.api.nvim_win_call(code, asm_highlight) end
	end))
end

local function asm_close()
	if asmv.win and vim.api.nvim_win_is_valid(asmv.win) then vim.api.nvim_win_close(asmv.win, true) end
	asmv.win = nil
end

local function asm_open(level)
	local file = code_file()
	local ft = file and vim.bo[find_buf(file)].filetype
	if ft ~= "c" and ft ~= "cpp" then return vim.notify(":Asm é para C e C++", vim.log.levels.WARN) end
	vim.cmd("silent! update")
	asmv.src, asmv.level = file, (level and level ~= "") and level or "0"
	if not (asmv.buf and vim.api.nvim_buf_is_valid(asmv.buf)) then
		asmv.buf = vim.api.nvim_create_buf(false, true)
		vim.bo[asmv.buf].bufhidden = "hide"
		vim.bo[asmv.buf].filetype = "nasm"
		vim.api.nvim_buf_set_name(asmv.buf, "[asm]")
		vim.keymap.set("n", "q", asm_close, { buffer = asmv.buf, desc = "Fechar o asm" })
	end
	if not (asmv.win and vim.api.nvim_win_is_valid(asmv.win)) then
		local code = run.code_win and vim.api.nvim_win_is_valid(run.code_win) and run.code_win or vim.api.nvim_get_current_win()
		quietly(function()
			vim.api.nvim_set_current_win(code)
			vim.cmd("noautocmd rightbelow vsplit")
			asmv.win = vim.api.nvim_get_current_win()
			vim.api.nvim_win_set_buf(asmv.win, asmv.buf)
			for option, value in pairs({ number = false, relativenumber = false, signcolumn = "no", wrap = false,
				list = false, cursorline = false, statuscolumn = "", foldcolumn = "0" }) do
				vim.wo[asmv.win][option] = value
			end
			vim.api.nvim_set_current_win(code)
		end)
	end
	asm_refresh()
end

vim.api.nvim_create_user_command("Asm", function(o) asm_open(o.args) end,
	{ nargs = "?", desc = "Assembly gerado pelo gcc (:Asm 2 para -O2)" })

local asm_group = vim.api.nvim_create_augroup("RiceAsm", { clear = true })
vim.api.nvim_create_autocmd({ "CursorMoved", "CursorMovedI" }, {
	group = asm_group,
	callback = function()
		if asmv.win and vim.api.nvim_win_is_valid(asmv.win) then asm_highlight() end
	end,
})
vim.api.nvim_create_autocmd("BufWritePost", {
	group = asm_group,
	callback = function(args)
		if asmv.win and vim.api.nvim_win_is_valid(asmv.win) and vim.api.nvim_buf_get_name(args.buf) == asmv.src then
			asm_refresh()
		end
	end,
})

-- ---- :Memoria e :Caso ----------------------------------------------------------
vim.api.nvim_create_user_command("Memoria", function() run_file("mem") end,
	{ desc = "Roda no valgrind: vazamentos e acessos errados de memória" })

-- Salva a entrada e a saída esperada atuais como a1.in/a1.out, a2... (nunca sobrescreve).
vim.api.nvim_create_user_command("Caso", function()
	local file = code_file()
	if not file then return end
	local ins, outs = split_cases(box_lines(input_path(file))), split_cases(box_lines(expected_path(file)))
	if #ins == 0 and #outs == 0 then
		return vim.notify("Caso: as caixas estão vazias (Alt+I entrada, Alt+O saída esperada)", vim.log.levels.WARN)
	end
	local dir, name = vim.fn.fnamemodify(file, ":h"), vim.fn.fnamemodify(file, ":t:r")
	local n, saved = 0, {}
	for i = 1, math.max(#ins, #outs) do
		repeat
			n = n + 1
		until vim.fn.filereadable(dir .. "/" .. name .. n .. ".in") == 0 and vim.fn.filereadable(dir .. "/" .. name .. n .. ".out") == 0
		local base = dir .. "/" .. name .. n
		vim.fn.writefile(ins[i] or {}, base .. ".in")
		if outs[i] then vim.fn.writefile(outs[i], base .. ".out") end
		table.insert(saved, name .. n)
	end
	vim.notify("Caso: salvos " .. table.concat(saved, ", ") .. " (.in/.out) ao lado de " .. vim.fn.fnamemodify(file, ":t") ..
		"\nCom as caixas vazias, o Ctrl+R passa a usar esses arquivos.")
end, { desc = "Salva as caixas como a1.in/a1.out" })

-- ---- Modelos para arquivo novo -----------------------------------------------
-- Só para arquivo que ainda não existe. Fica "sem mudanças": se nada for digitado,
-- o autosave não cria o arquivo.
local function guard(name, ext)
	return (name:upper():gsub("[^%w]", "_")) .. "_" .. (ext == "hpp" and "HPP" or "H")
end

local TEMPLATES = {
	c = function(root, name)
		if readable(root .. ".h") then return { '#include "' .. name .. '.h"', "", "" }, { 3, 0 } end
		return { "#include <stdio.h>", "#include <stdlib.h>", "#include <stdbool.h>", "",
			"int main(void) {", "\t", "\treturn 0;", "}" }, { 6, 1 }
	end,
	cpp = function(root, name)
		for _, e in ipairs({ "hpp", "h" }) do
			if readable(root .. "." .. e) then return { '#include "' .. name .. "." .. e .. '"', "", "" }, { 3, 0 } end
		end
		return { "#include <bits/stdc++.h>", "using namespace std;", "", "int main() {", "\t", "\treturn 0;", "}" }, { 5, 1 }
	end,
	h = function(_, name)
		local g = guard(name, "h")
		return { "#ifndef " .. g, "#define " .. g, "", "#include <stdbool.h>", "", "", "", "#endif" }, { 6, 0 }
	end,
	hpp = function(_, name)
		local g = guard(name, "hpp")
		return { "#ifndef " .. g, "#define " .. g, "", "", "", "#endif" }, { 4, 0 }
	end,
	asm = function()
		return { "section .data", "", "section .text", "global _start", "", "_start:", "\t",
			"\tmov     rax, 60  ; exit(0)", "\txor     rdi, rdi", "\tsyscall" }, { 7, 1 }
	end,
}
TEMPLATES.cc, TEMPLATES.cxx, TEMPLATES.hh, TEMPLATES.nasm = TEMPLATES.cpp, TEMPLATES.cpp, TEMPLATES.hpp, TEMPLATES.asm

vim.api.nvim_create_autocmd("BufNewFile", {
	group = vim.api.nvim_create_augroup("RiceTemplates", { clear = true }),
	pattern = { "*.c", "*.cpp", "*.cc", "*.cxx", "*.h", "*.hpp", "*.hh", "*.asm", "*.nasm" },
	callback = function(args)
		local file = vim.api.nvim_buf_get_name(args.buf)
		if file:sub(1, #inputs + 1) == inputs .. "/" then return end
		local root, ext = file:match("^(.*)%.([^./]+)$")
		local make = root and TEMPLATES[ext]
		if not make then return end
		local lines, cursor = make(root, vim.fn.fnamemodify(file, ":t:r"))
		vim.api.nvim_buf_set_lines(args.buf, 0, -1, false, lines)
		vim.bo[args.buf].modified = false
		vim.schedule(function()
			if vim.api.nvim_get_current_buf() == args.buf then pcall(vim.api.nvim_win_set_cursor, 0, cursor) end
		end)
	end,
})

-- -----------------------------------------------------------------------------
-- 10c. Dobrar blocos (como no VSCode)
-- -----------------------------------------------------------------------------
-- Funções, if, for, while, struct... encolhem até a primeira linha:
--   int soma(int a, int b) {  ··· 15 linhas }
-- A coluna da esquerda mostra ▾ (aberto) e ▸ (fechado); clicar troca. O arquivo
-- sempre abre com tudo aberto. Em C/C++ e parecidos decide pelas { } (com a { na
-- linha de baixo, o bloco começa no for/if); em Assembly cada rótulo dobra até o
-- próximo; nas outras, pelo treesitter ou pela indentação.
opt.foldlevelstart = 99
opt.foldtext = "v:lua.rice_foldtext()"
opt.fillchars:append({ fold = " " })
opt.statuscolumn = "%s%=%l %#FoldColumn#%@v:lua.rice_fold_click@%{v:lua.rice_fold_mark()}%X%* "

-- C, C++ e parecidos: os blocos vêm das { } (fora de strings e comentários).
-- Com a { sozinha na linha (estilo for(...) / { ), o bloco começa na linha de
-- cima, como no VSCode: a seta fica no for, no if, no else e na assinatura.
-- O cálculo é do arquivo inteiro e só se repete quando o texto muda.
local brace_cache = {}

local function brace_levels(lines)
	local stack, vals, starts = {}, {}, {}
	local in_comment = false
	for i, line in ipairs(lines) do
		local d0 = #stack
		local low, j, n, quote = d0, 1, #line, nil
		while j <= n do
			local c, two = line:sub(j, j), line:sub(j, j + 1)
			if in_comment then
				if two == "*/" then in_comment = false; j = j + 1 end
			elseif quote then
				if c == "\\" then j = j + 1 elseif c == quote then quote = nil end
			elseif two == "//" then
				break
			elseif two == "/*" then
				in_comment = true; j = j + 1
			elseif c == '"' or (c == "'" and not line:sub(j - 1, j - 1):match("%x")) then
				quote = c   -- ' depois de dígito é separador (1'000), não letra
			elseif c == "{" then
				table.insert(stack, i)
			elseif c == "}" and #stack > 0 then
				table.remove(stack)
				low = math.min(low, #stack)
			end
			j = j + 1
		end
		local cover = math.max(d0, #stack)
		vals[i] = cover
		if #stack > low then
			local level = low + 1
			-- { sozinha: o bloco começa na última linha com texto acima (for, if, else...).
			local k = i - 1
			while k > 0 and not lines[k]:match("%S") do k = k - 1 end
			if line:match("^%s*{%s*$") and k > 0 and not starts[k] and vals[k] == low
				and not lines[k]:match(";%s*$") and not lines[k]:match("^%s*//") then
				starts[k] = level
				for m = k + 1, i - 1 do vals[m] = level end
			else
				starts[i] = level
			end
		end
	end
	return vals, starts
end

local function brace_data(buf)
	local tick = vim.api.nvim_buf_get_changedtick(buf)
	local c = brace_cache[buf]
	if not c or c.tick ~= tick then
		local vals, starts = brace_levels(vim.api.nvim_buf_get_lines(buf, 0, -1, false))
		c = { tick = tick, vals = vals, starts = starts }
		brace_cache[buf] = c
	end
	return c
end

function _G.rice_brace_fold(lnum)
	local c = brace_data(vim.api.nvim_get_current_buf())
	if c.starts[lnum] then return ">" .. c.starts[lnum] end
	return tostring(c.vals[lnum] or 0)
end

vim.api.nvim_create_autocmd({ "BufWipeout", "BufDelete" }, {
	callback = function(args) brace_cache[args.buf] = nil end,
})

local BRACE_EXPR = "v:lua.rice_brace_fold(v:lnum)"

function _G.rice_fold_mark()
	local l = vim.v.lnum
	if vim.v.virtnum ~= 0 then return " " end
	if vim.fn.foldclosed(l) == l then return "▸" end
	if vim.wo.foldmethod == "expr" and vim.wo.foldexpr == BRACE_EXPR then
		return brace_data(vim.api.nvim_get_current_buf()).starts[l] and "▾" or " "
	end
	local level = vim.fn.foldlevel(l)
	if level > 0 and level > vim.fn.foldlevel(l - 1) then return "▾" end
	return " "
end

function _G.rice_fold_click(_, _, button)
	if button ~= "l" then return end
	local pos = vim.fn.getmousepos()
	if pos.line == 0 or pos.winid == 0 then return end
	vim.api.nvim_win_call(pos.winid, function()
		if vim.fn.foldclosed(pos.line) ~= -1 then
			vim.cmd(pos.line .. "foldopen")
		elseif vim.fn.foldlevel(pos.line) > 0 then
			vim.cmd(pos.line .. "foldclose")
		end
	end)
end

-- A linha dobrada mantém as cores do código e ganha a contagem no fim.
local NO_HL = { spell = true, nospell = true, conceal = true }
function _G.rice_foldtext()
	local s, e = vim.v.foldstart, vim.v.foldend
	local buf = vim.api.nvim_get_current_buf()
	local line = vim.fn.getline(s)
	local use_ts = vim.treesitter.highlighter.active[buf] ~= nil
	local chunks, text, hl, width = {}, "", nil, 0
	local function push(piece, group)
		if group ~= hl then
			if text ~= "" then table.insert(chunks, { text, hl or "Normal" }) end
			text, hl = "", group
		end
		text = text .. piece
	end
	for i = 1, #line do
		local ch, group = line:sub(i, i), nil
		if use_ts then
			local caps = vim.treesitter.get_captures_at_pos(buf, s - 1, i - 1)
			for j = #caps, 1, -1 do
				if not NO_HL[caps[j].capture] and caps[j].capture:sub(1, 1) ~= "_" then
					group = "@" .. caps[j].capture
					break
				end
			end
		else
			local name = vim.fn.synIDattr(vim.fn.synIDtrans(vim.fn.synID(s, i, 1)), "name")
			group = name ~= "" and name or nil
		end
		if ch == "\t" then
			local n = vim.bo.tabstop - width % vim.bo.tabstop
			push(string.rep(" ", n), group)
			width = width + n
		else
			push(ch, group)
			width = width + 1
		end
	end
	if text ~= "" then table.insert(chunks, { text, hl or "Normal" }) end
	-- Com a { na linha de baixo (for(...) / {), ela aparece aqui: for(...) { ··· 4 linhas }
	local brace_below = not line:match("{%s*$") and vim.fn.getline(s + 1):match("^%s*{%s*$")
	if brace_below then table.insert(chunks, { " {", "Delimiter" }) end
	table.insert(chunks, { "  ··· " .. (e - s) .. (e - s == 1 and " linha " or " linhas "), "Comment" })
	if line:match("{%s*$") or brace_below then table.insert(chunks, { "}", "Delimiter" }) end
	return chunks
end

-- Rótulo global abre uma dobra; rótulo local (.loop:) uma dobra dentro dela.
function _G.rice_asm_fold(lnum)
	local line = vim.fn.getline(lnum)
	if line:match("^%s*section") or line:match("^%s*%.section") or line:match("^%s*%.text") or line:match("^%s*%.data") then
		return "0"
	end
	if line:match("^%.[%w_]+:") then return ">2" end
	if line:match("^[%w_%$@%?][%w_%.%$@%?]*:") then return ">1" end
	return "="
end

local BRACE_FT = { c = true, cpp = true, arduino = true, cuda = true, objc = true, objcpp = true,
	java = true, cs = true, javascript = true, typescript = true, glsl = true, rust = true, go = true }

vim.api.nvim_create_autocmd("FileType", {
	group = vim.api.nvim_create_augroup("RiceFolds", { clear = true }),
	callback = function(args)
		if vim.bo[args.buf].buftype ~= "" or vim.api.nvim_get_current_buf() ~= args.buf then return end
		local ft, o = args.match, vim.opt_local
		local lang = vim.treesitter.language.get_lang(ft)
		if BRACE_FT[ft] then
			o.foldmethod, o.foldexpr = "expr", BRACE_EXPR
		elseif vim.treesitter.highlighter.active[args.buf] and lang and vim.treesitter.query.get(lang, "folds") then
			o.foldmethod, o.foldexpr = "expr", "v:lua.vim.treesitter.foldexpr()"
		elseif ft == "nasm" or ft == "asm" then
			o.foldmethod, o.foldexpr = "expr", "v:lua.rice_asm_fold(v:lnum)"
		else
			o.foldmethod = "indent"
		end
		o.foldlevel = 99
	end,
})

-- Ctrl+Shift+[ encolhe e Ctrl+Shift+] abre o bloco do cursor, como no VSCode.
-- Alt+[ e Alt+] fazem o mesmo (teclados ABNT2 e terminais que não mandam o Ctrl+Shift).
local function fold(cmd) return function() vim.cmd("silent! normal! " .. cmd) end end
for _, key in ipairs({ "<C-S-[>", "<C-{>", "<A-[>" }) do
	map({ "n", "i" }, key, fold("zc"), { desc = "Encolher o bloco" })
end
for _, key in ipairs({ "<C-S-]>", "<C-}>", "<A-]>" }) do
	map({ "n", "i" }, key, fold("zo"), { desc = "Abrir o bloco" })
end

-- -----------------------------------------------------------------------------
-- 11. Mapa de atalhos (which-key) e menu do Espaço
-- -----------------------------------------------------------------------------
-- F1, em qualquer modo, mostra todos os atalhos do modo atual com a descrição.
-- No modo normal, Espaço abre um menu curto; esperar um pouco mostra as opções.
map("n", "<leader>s", "<Cmd>update<CR>", { desc = "Salvar" })
map("n", "<leader>q", "<Cmd>confirm qa<CR>", { desc = "Sair" })
map("n", "<leader>o", "<Cmd>Org<CR>", { desc = "Organizar os espaços (:Org)" })
map("x", "<leader>o", ":Org<CR>", { silent = true, desc = "Organizar os espaços da seleção" })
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
map("n", "<leader>h", alternate, { desc = "Trocar entre .c e .h (Alt+H)" })
map("n", "<leader>p", "<Cmd>Prototipos<CR>", { desc = "Atualizar o .h pelo .c (:Prototipos)" })
map("n", "<leader>a", function()
	if asmv.win and vim.api.nvim_win_is_valid(asmv.win) then asm_close() else asm_open() end
end, { desc = "Ver o Assembly gerado (:Asm)" })
map("n", "<leader>v", function() run_file("mem") end, { desc = "Procurar erros de memória (:Memoria)" })
map("n", "<leader>n", "<Cmd>Caso<CR>", { desc = "Salvar as caixas como a1.in/a1.out (:Caso)" })
map("n", "<leader>z", fold("zM"), { desc = "Encolher todos os blocos" })
map("n", "<leader>Z", fold("zR"), { desc = "Abrir todos os blocos" })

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
