from pathlib import Path

import pytest
from lupa import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]

LUA_BOOTSTRAP = r"""
love = {
    graphics = {
        getWidth = function() return 400 end,
        getHeight = function() return 600 end,
        newImage = function(path)
            local width, height = path:find("ship") and 70 or 55, path:find("ship") and 70 or 56
            return {getWidth = function() return width end, getHeight = function() return height end}
        end,
        newFont = function(size)
            _G.createdFonts = (_G.createdFonts or 0) + 1
            return {size = size}
        end,
        setBlendMode = function() end,
        setColor = function() end,
        draw = function(_, x, y) _G.lastDrawX, _G.lastDrawY = x, y end,
        circle = function() end,
        rectangle = function() end,
        setFont = function() end,
        print = function() end
    },
    audio = {setVolume = function() end},
    keyboard = {
        pressed = {},
        isDown = function(...)
            for i = 1, select("#", ...) do
                if love.keyboard.pressed[select(i, ...)] then return true end
            end
            return false
        end
    }
}

local function fakeSound()
    local sound = {}
    function sound:setLooping() end
    function sound:isPlaying() return false end
    function sound:play() end
    function sound:pause() end
    function sound:stop() end
    function sound:clone() return fakeSound() end
    return sound
end

local utils = require("src.utils")
utils.generateSound = function() return fakeSound() end
package.loaded["src.particle"] = {new = function() return {} end}
package.loaded["src.shop"] = {isPurchased = function() return false end}
"""


@pytest.fixture
def lua():
    runtime = LuaRuntime(unpack_returned_tuples=True)
    runtime.execute(f"package.path = {str(ROOT)!r} .. '/?.lua;' .. {str(ROOT)!r} .. '/?/init.lua;' .. package.path")
    runtime.execute(LUA_BOOTSTRAP)
    return runtime


def test_player_stays_inside_horizontal_bounds_and_dash(lua):
    assert lua.execute(
        """
        local Player = require("src.player")
        local player = Player.new()
        player.x = 362
        love.keyboard.pressed = {right = true}
        player:update(1, {})
        assert(player.x == 362)
        player.x = 0
        love.keyboard.pressed = {left = true}
        player:update(1, {})
        assert(player.x == 0)
        player.x = 350
        love.keyboard.pressed = {right = true}
        player:dash()
        player:update(0.15, {})
        assert(player.x == 362)
        return true
        """
    )


def test_player_hitbox_matches_visible_sprite(lua):
    assert lua.execute(
        """
        local Player = require("src.player")
        local player = Player.new()
        assert(player.width == 38 and player.height == 42)
        assert(player.x == 181 and player.y == 500)
        player:draw()
        assert(_G.lastDrawX == player.x - 16 and _G.lastDrawY == player.y - 14)
        return true
        """
    )


def test_player_shoot_cooldown_and_damage_immunity(lua):
    assert lua.execute(
        """
        local Player = require("src.player")
        local player = Player.new()
        player:shoot()
        assert(#player.bullets == 2)
        player:shoot()
        assert(#player.bullets == 2)
        player:update(0.2, {})
        player:shoot()
        assert(#player.bullets == 4)
        assert(player:takeDamage() and player.lives == 2)
        assert(not player:takeDamage() and player.lives == 2)
        player.invulnerableTimer = 0
        player.shieldTimer = 1
        assert(not player:takeDamage() and player.lives == 2 and player.shieldTimer == 0)
        return true
        """
    )


def test_alien_hitboxes_match_artwork_and_spawn_inside_screen(lua):
    assert lua.execute(
        """
        local Alien = require("src.alien")
        local alien = Alien.new(0, 0)
        local boss = Alien.new(0, 0, true)
        assert(alien.width == 55 and alien.height == 28)
        assert(boss.width == 165 and boss.height == 84)
        assert(alien:spawnBullet()[1].x == alien.width / 2 - 2)
        return true
        """
    )


def test_rectangle_collision_edges_and_overlap(lua):
    assert lua.execute(
        """
        local utils = require("src.utils")
        assert(utils.checkCollision(0, 0, 10, 10, 9, 9, 10, 10))
        assert(not utils.checkCollision(0, 0, 10, 10, 10, 0, 10, 10))
        return true
        """
    )


def test_font_cache_and_frame_independent_particle_drag(lua):
    assert lua.execute(
        """
        local utils = require("src.utils")
        local first = utils.getFont(12)
        local second = utils.getFont(12)
        assert(first == second and _G.createdFonts == 1)

        package.loaded["src.particle"] = nil
        local Particle = require("src.particle")
        local oneStep = Particle.new(0, 0)
        oneStep.vx = 10
        oneStep:update(1 / 30)
        local twoSteps = Particle.new(0, 0)
        twoSteps.vx = 10
        twoSteps:update(1 / 60)
        twoSteps:update(1 / 60)
        assert(math.abs(oneStep.vx - twoSteps.vx) < 0.000001)
        return true
        """
    )


def test_leaderboard_parser_accepts_field_order_and_rejects_bad_payloads(lua):
    assert lua.execute(
        """
        local network = require("src.network")
        local scores, err = network.parseScores('[{"date":"today","score":123,"name":"ACE"}]')
        assert(not err and #scores == 1 and scores[1].name == "ACE" and scores[1].score == 123)
        local empty = network.parseScores("[]")
        assert(#empty == 0)
        local invalid, parseError = network.parseScores("server unavailable")
        assert(not invalid and parseError)
        return true
        """
    )


def test_network_callbacks_report_score_and_connection_failures(lua):
    assert lua.execute(
        r"""
        local queues = {
            scores_response = {
                'normal\n[{"date":"today","score":123,"name":"ACE"}]',
                "normal\n__NETWORK_ERROR__"
            },
            post_done = {"normal\nerror"}
        }
        love.thread = {
            getChannel = function(name)
                return {
                    pop = function()
                        return table.remove(queues[name], 1)
                    end
                }
            end
        }
        local network = require("src.network")
        local received, scoreError, submitted
        network.onScoresReceived = function(scores, err, mode)
            received = (received or 0) + 1
            scoreError = err
            assert(mode == "normal")
            if not err then assert(scores[1].name == "ACE") end
        end
        network.onScoreSubmitted = function(success) submitted = success end
        network.update()
        assert(received == 2 and scoreError and submitted == false)
        return true
        """
    )


def test_network_requests_carry_the_selected_difficulty(lua):
    assert lua.execute(
        """
        local started = {}
        love.thread = {
            newThread = function(source)
                return {
                    start = function(_, ...)
                        table.insert(started, {source = source, args = {...}})
                    end,
                    isRunning = function() return true end
                }
            end
        }
        local network = require("src.network")
        network.fetchScores("hardcore")
        network.postScore("ACE", 123, "normal")
        assert(started[1].args[2] == "hardcore")
        assert(started[2].args[4] == "normal")
        local accepted = pcall(function() network.fetchScores("unknown") end)
        assert(not accepted)
        return true
        """
    )
