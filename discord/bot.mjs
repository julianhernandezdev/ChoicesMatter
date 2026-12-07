// Discord glue for the group-vote spike. Game rules live in session.mjs.
import { fileURLToPath } from "node:url";
import {
  ActionRowBuilder, ButtonBuilder, ButtonStyle, Client, EmbedBuilder, Events,
  GatewayIntentBits, MessageFlags, PermissionFlagsBits, SlashCommandBuilder, StringSelectMenuBuilder,
} from "discord.js";
import { loadLibrary, searchLibrary } from "./library.mjs";
import { renderResult, renderScene, renderWarnings } from "./render.mjs";
import {
  MODES, QUORUM_OPTIONS, TIMER_OPTIONS, VISIBILITY_OPTIONS,
  begin, canEnd, castVote, closeVote, createSession, createVoteTimer, updateSettings,
} from "./session.mjs";

const { DISCORD_TOKEN, DISCORD_GUILD_ID } = process.env;
if (!DISCORD_TOKEN || !DISCORD_GUILD_ID) {
  console.error("Set DISCORD_TOKEN and DISCORD_GUILD_ID in discord/.env (see .env.example).");
  process.exit(1);
}

const library = loadLibrary(fileURLToPath(new URL("..", import.meta.url)));
const games = new Map(); // channel id -> game
let nextId = 0;

const command = new SlashCommandBuilder()
  .setName("cm")
  .setDescription("Play Choices Matter together")
  .addSubcommand((sub) => sub
    .setName("play")
    .setDescription("Start a story in this channel; you become the host")
    .addStringOption((option) => option
      .setName("story").setDescription("Story to play").setRequired(true).setAutocomplete(true)))
  .addSubcommand((sub) => sub.setName("stop").setDescription("End the game in this channel (host, or members with Manage Messages)"));

// --- Messages ---

const button = (game, action, label, style) =>
  new ButtonBuilder().setCustomId(`cm:${game.session.id}:${action}`).setLabel(label).setStyle(style);

const embed = (data) => new EmbedBuilder()
  .setTitle(data.title)
  .setDescription(data.description)
  .setColor(data.color)
  .setFooter({ text: data.footer });

function payload(game) {
  const { session } = game;
  if (session.phase === "warnings") {
    return {
      embeds: [embed(renderWarnings(session))],
      components: [new ActionRowBuilder().addComponents(button(game, "begin", "Begin", ButtonStyle.Success))],
    };
  }
  const data = renderScene(session);
  const rows = [];
  for (let i = 0; i < data.buttons.length; i += 5) {
    rows.push(new ActionRowBuilder().addComponents(data.buttons.slice(i, i + 5).map(
      (b) => button(game, `vote:${session.round}:${b.index}`, b.label, ButtonStyle.Primary))));
  }
  if (session.phase === "voting") {
    rows.push(new ActionRowBuilder().addComponents(
      button(game, `close:${session.round}`, "Close now", ButtonStyle.Secondary),
      button(game, "settings", "Settings", ButtonStyle.Secondary),
    ));
  }
  return { embeds: [embed(data)], components: rows };
}

const SETTING_MENUS = [
  { key: "mode", options: MODES, label: (v) => `Close rule: ${v}` },
  { key: "seconds", options: TIMER_OPTIONS, label: (v) => `Timer length: ${v}s` },
  { key: "quorum", options: QUORUM_OPTIONS, label: (v) => `Quorum: ${v} voters` },
  { key: "visibility", options: VISIBILITY_OPTIONS, label: (v) => `Votes: ${v === "live" ? "live counts" : "hidden until close"}` },
];

function settingsPanel(game) {
  return {
    content: "Vote settings. Changes apply to the open vote; timer length and quorum count only in their own mode.",
    components: SETTING_MENUS.map(({ key, options, label }) => new ActionRowBuilder().addComponents(
      new StringSelectMenuBuilder()
        .setCustomId(`cm:${game.session.id}:set:${key}`)
        .addOptions(options.map((v) => ({
          label: label(v), value: String(v), default: game.session.settings[key] === v,
        }))),
    )),
  };
}

const whisper = (interaction, content) =>
  interaction.reply({ content, flags: MessageFlags.Ephemeral });

// Remembers an in-flight message edit so a closing vote can wait for it, and a late
// redraw can't put buttons back on a closed scene.
function track(game, promise) {
  const settled = promise.catch((error) => console.error(error.message));
  game.pending.add(settled);
  settled.finally(() => game.pending.delete(settled));
  return settled;
}

// --- Game flow ---

const isLive = (game) => games.get(game.channel.id) === game;

function endGame(game) {
  game.timer.stop();
  if (isLive(game)) games.delete(game.channel.id);
}

async function postScene(game) {
  const message = await game.channel.send(payload(game));
  if (!isLive(game)) return message.edit({ components: [] }); // stopped while sending
  game.message = message;
  if (game.session.phase === "ended") endGame(game);
  else game.timer.restart();
}

async function close(game) {
  const message = game.message;
  if (!message) return false;
  const scene = renderScene(game.session);
  const result = closeVote(game.session);
  if (!result) return false;
  game.timer.stop();
  game.message = null;
  try {
    await Promise.all(game.pending);
    scene.footer = "Vote closed";
    await message.edit({
      embeds: [embed(scene).addFields({ name: "Result", value: renderResult(result) })],
      components: [],
    });
    await postScene(game);
  } catch (error) {
    console.error(`Ending game, could not post: ${error.message}`);
    endGame(game);
  }
  return true;
}

async function play(interaction) {
  const entry = library.find((e) => e.id === interaction.options.getString("story"));
  if (!entry) return whisper(interaction, "Unknown story. Pick one from the suggestions.");
  if (games.has(interaction.channelId)) {
    return whisper(interaction, "A game is already running here. Its host, or a member with Manage Messages, can end it with /cm stop.");
  }
  if (!interaction.channel?.isSendable()) return whisper(interaction, "I can't post in this channel.");

  const session = createSession({ entry, hostId: interaction.user.id, id: `${Date.now().toString(36)}-${++nextId}` });
  const game = { session, channel: interaction.channel, message: null, pending: new Set() };
  game.timer = createVoteTimer(session, () => close(game));
  games.set(interaction.channelId, game); // reserve the channel before awaiting

  await interaction.deferReply({ flags: MessageFlags.Ephemeral });
  try {
    await postScene(game);
    await interaction.editReply(`Started **${entry.title}**. You are the host.`);
  } catch (error) {
    endGame(game);
    await interaction.editReply(`Couldn't post here (${error.message}). Check my View Channel, Send Messages and Embed Links permissions.`);
  }
}

async function stop(interaction) {
  const game = games.get(interaction.channelId);
  if (!game) return whisper(interaction, "No game is running here.");
  const isModerator = interaction.memberPermissions?.has(PermissionFlagsBits.ManageMessages);
  if (!canEnd(game.session, interaction.user.id, isModerator)) {
    return whisper(interaction, "Only the host or a member with Manage Messages can end the game.");
  }
  endGame(game);
  await whisper(interaction, "Game ended.");
  if (game.message) await track(game, game.message.edit({ components: [] }));
}

async function onVote(interaction, game, round, index) {
  const vote = castVote(game.session, interaction.user.id, index, round);
  if (!vote.ok) return whisper(interaction, vote.reason);
  game.timer.sync(); // re-arms a timer that ran out with no votes
  const hidden = game.session.settings.visibility === "hidden";
  await track(game, interaction.update(payload(game)));
  if (hidden && game.session.round === round) {
    track(game, interaction.followUp({ content: `You voted for ${index + 1}.`, flags: MessageFlags.Ephemeral }));
  }
  if (vote.closeNow) await close(game);
}

async function onSetting(interaction, game, key, raw) {
  const value = key === "seconds" || key === "quorum" ? Number(raw) : raw;
  const change = updateSettings(game.session, { [key]: value });
  if (!change.ok) return whisper(interaction, "That setting isn't valid.");
  if (change.restartTimer) game.timer.restart();
  await interaction.update(settingsPanel(game));
  if (change.closeNow) return close(game);
  if (game.message) await track(game, game.message.edit(payload(game)));
}

async function onComponent(interaction) {
  const [, id, action, first, second] = interaction.customId.split(":");
  const game = games.get(interaction.channelId);
  if (!game || game.session.id !== id) return whisper(interaction, "That game is over.");
  if (action === "vote") return onVote(interaction, game, Number(first), Number(second));
  if (interaction.user.id !== game.session.hostId) return whisper(interaction, "Only the host can do that.");

  if (action === "begin") {
    if (!begin(game.session)) return whisper(interaction, "Already started.");
    await interaction.update(payload(game));
    if (game.session.phase === "ended") endGame(game);
    else game.timer.restart();
  } else if (action === "close") {
    if (Number(first) !== game.session.round) return whisper(interaction, "That vote is already closed.");
    if (game.session.votes.size === 0) return whisper(interaction, "No votes yet.");
    await interaction.deferUpdate();
    await close(game);
  } else if (action === "settings") {
    await interaction.reply({ ...settingsPanel(game), flags: MessageFlags.Ephemeral });
  } else if (action === "set") {
    await onSetting(interaction, game, first, interaction.values[0]);
  }
}

// --- Client ---

const client = new Client({ intents: [GatewayIntentBits.Guilds] });

client.once(Events.ClientReady, async (ready) => {
  await ready.application.commands.set([command.toJSON()], DISCORD_GUILD_ID);
  console.log(`Logged in as ${ready.user.tag}. ${library.length} stories ready.`);
});

client.on(Events.InteractionCreate, async (interaction) => {
  try {
    if (interaction.isAutocomplete()) {
      await interaction.respond(searchLibrary(library, interaction.options.getFocused())
        .map((e) => ({ name: e.title.slice(0, 100), value: e.id.slice(0, 100) })));
    } else if (interaction.isChatInputCommand() && interaction.commandName === "cm") {
      await (interaction.options.getSubcommand() === "play" ? play : stop)(interaction);
    } else if (interaction.isMessageComponent() && interaction.customId.startsWith("cm:")) {
      await onComponent(interaction);
    }
  } catch (error) {
    console.error(error);
  }
});

client.login(DISCORD_TOKEN);
