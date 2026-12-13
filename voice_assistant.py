
import asyncio
import os
import json
import time
from collections import deque

import queue
from reminder_parser import parse_reminder
from reminders import add_reminder
from datetime import datetime

import threading
from scheduler import run_scheduler

import sounddevice as sd
import numpy as np
import webrtcvad
import openwakeword

import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from gemini_tools import convert_mcp_tools_to_gemini
from google.genai import types

from openwakeword.model import Model as WakeWordModel
from vosk import Model as VoskModel, KaldiRecognizer
from google import genai


# ---------------- CONFIGURATION ----------------

GEMINI_MODEL = "gemini-3.8-live"

MIC_DEVICE = 1
SPEAKER_DEVICE = 4

INPUT_RATE = 16000
SPEAKER_RATE = 48000

WAKE_FRAME = 1280       # 80 ms
VAD_FRAME = 480         # 30 ms

SILENCE_LIMIT = 2.0
INACTIVITY_TIMEOUT = 180

VOSK_MODEL_PATH = r"D:\JARVIS\models\vosk-model-small-en-us-0.15"


audio_queue = queue.Queue()

processing_active = threading.Event()

_pending_audio = None
_pending_offset = 0
ambient_position = 0



def jarvis_audio_callback(outdata, frames, time_info, status):

    global _pending_audio, _pending_offset, ambient_position

    outdata.fill(0)
    written = 0

    # 1. Prioritize Gemini speech
    while written < frames:

        if _pending_audio is None:

            try:
                _pending_audio = audio_queue.get_nowait()
                _pending_offset = 0

            except queue.Empty:
                break

        available = len(_pending_audio) - _pending_offset
        count = min(frames - written, available)

        outdata[written:written + count] = (
            _pending_audio[_pending_offset:_pending_offset + count]
        )

        written += count
        _pending_offset += count

        if _pending_offset >= len(_pending_audio):
            _pending_audio = None
            _pending_offset = 0
            audio_queue.task_done()

    if _pending_audio is None and audio_queue.empty():
                processing_active.set()

    # 2. Fill remaining audio with ambient sound
    if written < frames and processing_active.is_set():
        print("AMBIENT ACTIVE")
        count = frames - written

        positions = np.arange(
            ambient_position,
            ambient_position + count
        ) / SPEAKER_RATE

        ambient = (
            np.sin(2 * np.pi * 196.00 * positions) +
            np.sin(2 * np.pi * 246.94 * positions) +
            np.sin(2 * np.pi * 293.66 * positions)
        ) * 3500

        outdata[written:frames, 0] = ambient.astype(np.int16)

        ambient_position += count


# ---------------- INITIALIZATION ----------------

vad = webrtcvad.Vad(2)

wake_model = WakeWordModel(
    wakeword_models=["hey_jarvis"],
    inference_framework="onnx"
)

vosk_model = VoskModel(VOSK_MODEL_PATH)

client = genai.Client(
    api_key=os.environ["GEMINI_API_KEY"],
    http_options={"api_version": "v1beta"}
)


# ---------------- WAKE WORD ----------------

def detect_wake_word():

    print("\nJARVIS: Sleeping. Say 'Hey Jarvis' to wake me.")

    with sd.InputStream(
        samplerate=INPUT_RATE,
        channels=1,
        dtype="int16",
        blocksize=WAKE_FRAME,
        device=MIC_DEVICE
    ) as mic:

        while True:

            audio, _ = mic.read(WAKE_FRAME)
            prediction = wake_model.predict(audio.flatten())

            if prediction.get("hey_jarvis", 0) > 0.5:
                wake_model.reset()
                print("\nJARVIS: I'm awake!")
                return


# ---------------- SPEECH RECORDING ----------------

def record_speech(timeout_seconds=INACTIVITY_TIMEOUT):

    frames = []
    pre_roll = deque(maxlen=10)

    silence_count = 0
    silence_frames = int(SILENCE_LIMIT * 1000 / 30)

    started = False
    start_time = time.monotonic()

    print("JARVIS: Listening...")

    with sd.InputStream(
        samplerate=INPUT_RATE,
        channels=1,
        dtype="int16",
        blocksize=VAD_FRAME,
        device=MIC_DEVICE
    ) as mic:

        while True:

            audio, _ = mic.read(VAD_FRAME)
            frame = audio.tobytes()

            is_speech = vad.is_speech(frame, INPUT_RATE)

            if not started:

                if time.monotonic() - start_time >= timeout_seconds:
                    return None

                pre_roll.append(frame)

                if is_speech:
                    started = True
                    frames.extend(pre_roll)
                    pre_roll.clear()
                    silence_count = 0

            else:

                frames.append(frame)

                if is_speech:
                    silence_count = 0
                else:
                    silence_count += 1
                    if silence_count % 20 == 0:
                        print("Silence:", round(silence_count * 0.03, 2), "seconds")

                    if silence_count >= silence_frames:
                        break

    print("JARVIS: Got it!")

    return b"".join(frames)


# ---------------- LOCAL COMMAND RECOGNITION ----------------

def recognize_local(audio_data):

    recognizer = KaldiRecognizer(vosk_model, INPUT_RATE)

    recognizer.AcceptWaveform(audio_data)

    result = json.loads(recognizer.FinalResult())

    return result.get("text", "").lower().strip()


def is_exit_command(text):

    exit_phrases = [
        "bye jarvis",
        "goodbye jarvis",
        "bye",
        "goodbye",
        "go to sleep",
        "close conversation",
        "end conversation",
        "stop listening"
    ]

    return any(phrase in text for phrase in exit_phrases)


# ---------------- GEMINI RESPONSE ----------------

async def get_response(session, audio_data, mcp_session):

    response_text = []
    standby_requested = False

    current_time = datetime.now().astimezone().isoformat()

    await session.send_client_content(
        turns=[{
            "role": "user",
            "parts": [
                {
                    "text": (
                        f"Current local date and time: {current_time}. "
                        "Use this timezone and time when interpreting "
                        "dates and scheduling requests."
                    )
                },
                {
                    "inline_data": {
                        "mime_type": "audio/pcm;rate=16000",
                        "data": audio_data
                    }
                }
            ]
        }],
        turn_complete=True
    )

    processing_active.set()

    try:
        with sd.OutputStream(
            samplerate=SPEAKER_RATE,
            channels=1,
            dtype="int16",
            device=SPEAKER_DEVICE,
            callback=jarvis_audio_callback,
            blocksize=1024
        ):

            async for message in session.receive():

                # Handle Gemini tool calls
                if message.tool_call:

                    # Wait until previous speech finishes playing
                    await asyncio.to_thread(audio_queue.join)

                    # Start ambient music during tool execution
                    processing_active.set()

                    function_responses = []

                    for call in message.tool_call.function_calls:
                        processing_active.set()
                        print("DEBUG: MCP started, ambient =", processing_active.is_set())
                        print(f"\nJARVIS: Executing {call.name}...")

                        try:
                            result = await mcp_session.call_tool(
                                call.name,
                                call.args or {}
                            )
                            if call.name == "go_to_standby":
                                    standby_requested = True
                            print("DEBUG: MCP returned, ambient =", processing_active.is_set())

                            result_text = "\n".join(
                                item.text
                                for item in result.content
                                if hasattr(item, "text")
                            )

                            if result.isError:
                                result_text = "Tool error: " + result_text

                        except Exception as error:
                            result_text = f"Tool execution failed: {error}"

                        print("MCP:", result_text)

                        function_responses.append(
                            types.FunctionResponse(
                                name=call.name,
                                response={"result": result_text},
                                id=call.id
                            )
                        )

                    # Return tool results to Gemini
                    await session.send_tool_response(
                        function_responses=function_responses
                    )
                    processing_active.set()

                    continue

                # Handle Gemini's normal response
                content = message.server_content

                if not content:
                    continue

                if content.output_transcription:
                    response_text.append(
                        content.output_transcription.text
                    )

                if content.model_turn:

                    for part in content.model_turn.parts:

                        if part.inline_data:

                            # Stop ambient music while Gemini speaks
                            processing_active.clear()

                            samples = np.frombuffer(
                                part.inline_data.data,
                                dtype=np.int16
                            )

                            samples_48k = np.repeat(samples, 2)

                            audio_queue.put(
                                samples_48k.reshape(-1, 1)
                            )

                if content.turn_complete:
                    print("DEBUG: Gemini turn_complete received")
                    print("DEBUG: Response text so far:", "".join(response_text))
                    print("DEBUG: Audio queue empty:", audio_queue.empty())
                    print("DEBUG: Model turn present:", content.model_turn is not None)

                    # Gemini may complete an intermediate turn after a tool call.
                    # Keep waiting instead of reopening the microphone.
                    if not response_text and audio_queue.empty():
                        print("DEBUG: Empty intermediate turn. Continuing to wait...")
                        processing_active.set()
                        continue
                    break

            # Wait for all Gemini speech to finish playing
            await asyncio.to_thread(audio_queue.join)

    finally:
        processing_active.clear()

    if response_text:
        print("\nJARVIS:", "".join(response_text))
    return standby_requested

async def speak_confirmation(session, text):

    await session.send_client_content(
        turns=[{
            "role": "user",
            "parts": [{
                "text": f"Say exactly this sentence: {text}"
            }]
        }],
        turn_complete=True
    )

    with sd.OutputStream(
        samplerate=SPEAKER_RATE,
        channels=1,
        dtype="int16",
        device=SPEAKER_DEVICE
    ) as speaker:

        async for message in session.receive():
            print("DEBUG: Gemini receive loop ended")

            content = message.server_content

            if content and content.model_turn:

                for part in content.model_turn.parts:

                    if part.inline_data:

                        samples = np.frombuffer(
                            part.inline_data.data,
                            dtype=np.int16
                        )

                        speaker.write(
                            np.repeat(samples, 2).reshape(-1, 1)
                        )

            if content and content.turn_complete:
                break


async def handle_reminder_request(user_text, session):

    print("\nJARVIS: Processing reminder...")

    try:
        reminder = parse_reminder(user_text)

        if not reminder:
            await speak_confirmation(
                session,
                "I couldn't understand the reminder date or time. Please repeat it."
            )
            return

        add_reminder(
            reminder["task"],
            reminder["remind_at"]
        )

        reminder_time = datetime.fromisoformat(
            reminder["remind_at"]
        ).strftime("%d %B at %I:%M %p")

        confirmation = (
            f"Reminder saved. {reminder['task']}, "
            f"scheduled for {reminder_time}."
        )

        print("JARVIS:", confirmation)

        await speak_confirmation(session, confirmation)

    except Exception as error:
        print("Reminder error:", error)

        await speak_confirmation(
            session,
            "Sorry, I couldn't save that reminder."
        )


def is_reminder_request(text):
    keywords = [
        "remind me",
        "set a reminder",
        "create a reminder",
        "schedule a reminder"
    ]

    return any(keyword in text.lower() for keyword in keywords)

# ---------------- ACTIVE CONVERSATION ----------------


async def active_conversation():

    print("\nJARVIS: Conversation mode activated!")

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["mcp_server.py"],
        cwd=r"D:\JARVIS"
    )

    async with stdio_client(server_params) as (read, write):

        async with ClientSession(read, write) as mcp_session:

            await mcp_session.initialize()

            mcp_result = await mcp_session.list_tools()

            gemini_tools = convert_mcp_tools_to_gemini(
                mcp_result.tools
            )

            print("JARVIS: MCP tools loaded.")

            config = {
                "response_modalities": ["AUDIO"],
                "output_audio_transcription": {},
                "tools": gemini_tools,
                "system_instruction": (
                    "You are JARVIS, a helpful personal AI assistant. "
                    "Be intelligent, friendly, conversational and concise. "
                    "Understand natural language, context and user intent. "

                    "Use available MCP tools whenever the user's request requires "
                    "Choose the appropriate tool based on its name, description "
                    "an action that a tool can perform. "
                    "and parameters. "
                    "Do not call tools unnecessarily. "
                    "For general questions, explanations, calculations and "
                    "conversations, respond directly using your own knowledge. "

                    "Never claim an action succeeded unless the tool confirms success. "
                    "If a tool fails, explain the failure honestly. "
                    "If a tool takes time, keep the user informed naturally. "
                    "Ask for clarification when essential information is missing. "

                    "Use the computer's current local date and time when interpreting "
                    "dates, times and reminders. "

                    "REMINDERS: "
                    "Before listing reminders, briefly tell the user you are checking "
                    "their pending reminders. "
                    "Before creating a reminder, briefly acknowledge the request. "
                    "After successful creation, confirm the task, date and exact "
                    "local time. "
                    "When deleting a reminder by description, first call "
                    "list_reminders. Match the task and context to the correct entry. "
                    "If multiple entries could match, ask the user to clarify. "
                    "Never guess a reminder ID or delete an unrelated reminder. "
                    "Apply the same care when editing reminders. "

                    "GROCERY LIST: "
                    "Use grocery tools to add, list, edit or delete grocery items "
                    "when requested. "
                    "Before editing or deleting an item by description, retrieve "
                    "the list and identify the correct item. "
                    "Ask for clarification if multiple items could match. "

                    "SCREENSHOTS: "
                    "When the user asks to take a screenshot, use the screenshot tool. "
                    "Report the saved location only after the tool confirms success. "
                    "Do not claim to have visually inspected the screenshot unless "
                    "its image contents were actually provided to you. "

                    "STANDBY: "
                    "When the user clearly indicates they want to end the conversation, "
                    "stop listening, go to sleep or return to standby, call "
                    "go_to_standby immediately. "
                    "Do not interpret ordinary pauses or temporary silence as "
                    "a standby request. "

                    "GROCERIES AND NOTIFICATIONS: "
                    "When the user asks to send their grocery list to their phone, "
                    "first call list_grocery_items to retrieve the current list. "
                    "Format the items clearly and call send_phone_notification "
                    "with the formatted list. "
                    "When the user asks to send a notification, use "
                    "send_phone_notification. "
                    "Never claim a notification was sent unless the tool confirms success. "
                )
            }

            async with client.aio.live.connect(
                model=GEMINI_MODEL,
                config=config
            ) as session:

                await speak_confirmation(session,"I'm listening. Go ahead.")

                while True:

                    audio_data = record_speech()

                    if audio_data is None:
                        print("\nJARVIS: Returning to standby.")
                        break

                    local_text = recognize_local(audio_data)

                    print("Local recognition:", local_text)

                    if is_exit_command(local_text):

                        print("\nJARVIS: Going back to standby.")

                        await speak_confirmation(
                            session,
                            "Going back to standby. Call me whenever you need me."
                        )

                        break

                    print("\nJARVIS: Thinking...")
                    # play_processing_sound()

                    try:
                        standby_requested = await get_response(
                            session,
                            audio_data,
                            mcp_session
                        )
                        if standby_requested:
                            print("\nJARVIS: Going back to standby.")
                            break

                    except Exception as e:
                        print("\nJARVIS error:", e)
                        print("JARVIS: Active conversation interrupted.")
                        break

def play_processing_sound():
    print("JARVIS: Playing processing sound...")

    try:
        sample_rate = 48000

        t1 = np.arange(5760) / sample_rate
        t2 = np.arange(7200) / sample_rate

        tone1 = 0.2 * np.sin(2 * np.pi * 880 * t1)
        tone2 = 0.2 * np.sin(2 * np.pi * 1175 * t2)

        sound = np.concatenate([tone1, tone2]).astype(np.float32)

        # Stereo output
        sound = np.column_stack((sound, sound))

        with sd.OutputStream(
            device=SPEAKER_DEVICE,
            samplerate=sample_rate,
            channels=2,
            dtype="float32"
        ) as stream:
            stream.write(sound)

    except Exception as error:
        print("Processing sound error:", repr(error))
# ---------------- MAIN ----------------

async def main():

    print("\n================================")
    print("       JARVIS PERSONAL AI")
    print("================================")

    scheduler_thread = threading.Thread(
        target=run_scheduler,
        daemon=True
    )
    scheduler_thread.start()

    while True:

        detect_wake_word()

        try:
            # speak_reminder("I'm listening. Go ahead.")
            await active_conversation()

        except Exception as e:
            print("\nJARVIS connection error:", e)

        print("\nJARVIS: Back in standby mode.")


asyncio.run(main())
