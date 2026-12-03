-- src/network.lua
local network = {}

local SERVER_URL = "http://127.0.0.1:8080"

-- Thread pool simples: 1 thread por requisição (ok para este caso)
local activeThreads = {}

-- Callback global que a main.lua registra
network.onScoresReceived = nil
network.onScoreSubmitted = nil

function network.parseScores(body)
    if type(body) ~= "string" or not body:match("^%s*%[") then
        return nil, "invalid response"
    end

    local scores = {}
    for object in body:gmatch("{([^{}]*)}") do
        local name = object:match('"name"%s*:%s*"([^"]*)"')
        local score = object:match('"score"%s*:%s*(%d+)')
        if not name or not score then return nil, "invalid response" end
        table.insert(scores, {name = name, score = tonumber(score)})
    end

    if #scores == 0 and not body:match("^%s*%[%s*%]%s*$") then
        return nil, "invalid response"
    end
    return scores
end

local function validMode(mode)
    if mode == nil then return "normal" end
    if mode ~= "normal" and mode ~= "hardcore" then
        error("invalid leaderboard mode: " .. tostring(mode))
    end
    return mode
end

-- Lê os scores (GET /scores) em background
function network.fetchScores(mode)
    mode = validMode(mode)
    local thread = love.thread.newThread([[
        local url, mode = ...
        local opened, p = pcall(io.popen, "curl -fsS --max-time 3 '" .. url .. "/scores?mode=" .. mode .. "' 2>&1")
        if not opened or not p then
            love.thread.getChannel("scores_response"):push(mode .. "\n__NETWORK_ERROR__")
            return
        end
        local readOk, body = pcall(function() return p:read("*a") or "" end)
        local closeOk, success = pcall(function() return p:close() end)
        if not readOk or not closeOk or not success then body = "__NETWORK_ERROR__" end
        love.thread.getChannel("scores_response"):push(mode .. "\n" .. body)
    ]])
    thread:start(SERVER_URL, mode)
    table.insert(activeThreads, thread)
end

-- Envia um score (POST /scores) em background
function network.postScore(name, score, mode)
    mode = validMode(mode)
    local thread = love.thread.newThread([[
        local url, name, score, mode = ...
        local payload = string.format('{"name":"%s","score":%d,"mode":"%s"}', name, score, mode)
        local cmd = string.format(
            "curl -fsS --max-time 3 -X POST -H 'Content-Type: application/json' -d @- '%s/scores'",
            url
        )
        local opened, p = pcall(io.popen, cmd, "w")
        if not opened or not p then
            love.thread.getChannel("post_done"):push(mode .. "\nerror")
            return
        end
        local writeOk, wrote = pcall(function() return p:write(payload) end)
        local closeOk, success = pcall(function() return p:close() end)
        love.thread.getChannel("post_done"):push(
            mode .. "\n" .. (writeOk and wrote and closeOk and success and "ok" or "error")
        )
    ]])
    thread:start(SERVER_URL, name, score, mode)
    table.insert(activeThreads, thread)
end

-- Chamado no love.update. Processa respostas das threads.
function network.update()
    -- Verifica respostas de GET /scores
    local ch = love.thread.getChannel("scores_response")
    local msg = ch:pop()
    while msg do
        if network.onScoresReceived then
            local separator = msg:find("\n", 1, true)
            local mode = separator and msg:sub(1, separator - 1) or nil
            local body = separator and msg:sub(separator + 1) or ""
            local scores, err = network.parseScores(body)
            if mode ~= "normal" and mode ~= "hardcore" then err = "invalid response"; scores = nil end
            network.onScoresReceived(scores or {}, err, mode)
        end
        msg = ch:pop()
    end

    local postChannel = love.thread.getChannel("post_done")
    msg = postChannel:pop()
    while msg do
        local separator = msg:find("\n", 1, true)
        local mode = separator and msg:sub(1, separator - 1) or nil
        local result = separator and msg:sub(separator + 1) or "error"
        if network.onScoreSubmitted then network.onScoreSubmitted(result == "ok", mode) end
        msg = postChannel:pop()
    end

    -- Limpa threads mortas
    for i = #activeThreads, 1, -1 do
        if not activeThreads[i]:isRunning() then
            table.remove(activeThreads, i)
        end
    end
end

return network