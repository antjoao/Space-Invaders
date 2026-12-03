from pathlib import Path

from lupa import LuaRuntime


ROOT = Path(__file__).resolve().parents[1]


def test_main_loop_caps_frame_time_autofires_and_registers_bullet_hits():
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.execute(f"package.path = {str(ROOT)!r} .. '/?.lua;' .. package.path")
    lua.execute(
        r"""
        local function sound()
            return {clone = function() return sound() end, play = function() end}
        end
        love = {
            graphics = {
                getWidth = function() return 400 end,
                getHeight = function() return 600 end,
                setDefaultFilter = function() end,
                newFont = function() return {} end,
                newCanvas = function()
                    return {setFilter = function() end}
                end,
                newShader = function()
                    return {send = function() end}
                end
            },
            audio = {setVolume = function() end},
            keyboard = {
                pressed = {},
                isDown = function(key) return love.keyboard.pressed[key] == true end
            },
            filesystem = {
                getInfo = function() return nil end,
                read = function() return "" end,
                write = function() return true end
            },
            event = {quit = function() end}
        }

        package.loaded["src.utils"] = {
            checkCollision = function(x1, y1, w1, h1, x2, y2, w2, h2)
                return x1 < x2 + w2 and x2 < x1 + w1 and y1 < y2 + h2 and y2 < y1 + h1
            end,
            getFont = function() return {} end,
            generateSound = function() return sound() end,
            drawPixelText = function() end
        }
        package.loaded["src.player"] = {
            new = function()
                local player = {
                    x = 200, y = 500, width = 38, height = 42, lives = 3,
                    bullets = {}, shootCount = 0, damageCount = 0
                }
                function player:update(dt) self.lastDt = dt end
                function player:shoot() self.shootCount = self.shootCount + 1 end
                function player:dash() end
                function player:stopSounds() end
                function player:takeDamage()
                    self.damageCount = self.damageCount + 1
                    return true
                end
                function player:draw() end
                package.loaded["src.player"].current = player
                return player
            end
        }
        package.loaded["src.alien"] = {
            new = function()
                local alien = {
                    x = 0, y = -20, width = 55, height = 28, hp = 1,
                    scoreValue = 10, shouldShoot = true
                }
                function alien:update()
                    local shouldShoot = self.shouldShoot
                    self.shouldShoot = false
                    return shouldShoot, false
                end
                function alien:spawnBullet()
                    local player = package.loaded["src.player"].current
                    return {{
                        x = player.x + player.width - 1, y = player.y + 10,
                        width = 4, height = 10, dead = false,
                        update = function() end
                    }}
                end
                function alien:takeDamage(amount)
                    self.hp = self.hp - amount
                    return self.hp <= 0
                end
                function alien:draw() end
                return alien
            end
        }
        package.loaded["src.network"] = {
            fetchScores = function() end,
            postScore = function() end,
            update = function() end
        }
        package.loaded["src.particle"] = {new = function() return {} end}
        package.loaded["src.powerup"] = {new = function() return {} end}
        package.loaded["src.floatingtext"] = {new = function() return {} end}
        package.loaded["src.achievements"] = {
            load = function() end, update = function() end, draw = function() end,
            updateStats = function() end, drawList = function() end
        }
        package.loaded["src.menu"] = {
            reset = function() end, update = function() end, draw = function() end,
            keypressed = function() return "play_normal" end
        }
        package.loaded["src.shop"] = {
            load = function() end, update = function() end,
            getCoins = function() return 0 end, addCoins = function() end
        }
        package.loaded["src.boss_dialogue"] = {
            update = function() end, draw = function() end, say = function() end
        }

        require("main")
        love.load()
        love.keypressed("return")
        love.keyboard.pressed.space = true
        for _ = 1, 75 do love.update(1) end

        local player = package.loaded["src.player"].current
        assert(player.shootCount > 0)
        assert(player.damageCount > 0)
        assert(player.lastDt == 1 / 30)
        """
    )
