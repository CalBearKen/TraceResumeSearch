import os
import json
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
import google.generativeai as genai
from google.ai.generativelanguage_v1beta.types import Part, FunctionResponse
from google.protobuf.struct_pb2 import Struct
from openai import OpenAI

logger = logging.getLogger("llm_backends")

class LLMBackend(ABC):
    @abstractmethod
    def start_session(self, system_prompt: str, tool_declaration: Any) -> None:
        """Initializes the backend session (starts chat or sets up message history)."""
        pass

    @abstractmethod
    async def send_user_message(self, message: str) -> Dict[str, Any]:
        """Sends the user's initial query and returns a dict with 'text' and 'tool_calls'."""
        pass

    @abstractmethod
    async def send_tool_response(self, tool_name: str, tool_call_id: Optional[str], result: str) -> Dict[str, Any]:
        """Sends the result of a tool back to the model and returns the next response."""
        pass


class GeminiBackend(LLMBackend):
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY", "")
        genai.configure(api_key=api_key)
        self.model_name = "gemini-2.5-flash"
        self.chat = None
        self.model = None

    def start_session(self, system_prompt: str, tool_declaration: Any) -> None:
        self.model = genai.GenerativeModel(
            model_name=self.model_name,
            tools=[tool_declaration],
            system_instruction=system_prompt
        )
        self.chat = self.model.start_chat()

    async def send_user_message(self, message: str) -> Dict[str, Any]:
        # send_message is synchronous in the Google GenAI SDK, we wrap it in a thread/executor if needed,
        # but in this fastapp codebase we run it directly.
        response = self.chat.send_message(message)
        return self._parse_response(response)

    async def send_tool_response(self, tool_name: str, tool_call_id: Optional[str], result: str) -> Dict[str, Any]:
        resp_struct = Struct()
        resp_struct.update({"result": result})
        part = Part(
            function_response=FunctionResponse(
                name=tool_name,
                response=resp_struct
            )
        )
        response = self.chat.send_message(part)
        return self._parse_response(response)

    def _parse_response(self, response) -> Dict[str, Any]:
        text = None
        try:
            if response.text:
                text = response.text
        except ValueError:
            # Under some tool-calling states, accessing .text raises ValueError
            pass

        tool_calls = []
        for part in response.parts:
            if part.function_call:
                tool_calls.append({
                    "id": None, # Gemini doesn't use unique tool call IDs in the same way OpenAI does
                    "name": part.function_call.name,
                    "arguments": dict(part.function_call.args)
                })

        return {
            "text": text,
            "tool_calls": tool_calls
        }


class VLLMBackend(LLMBackend):
    def __init__(self, base_url: str, model_name: str):
        self.client = OpenAI(base_url=base_url, api_key="EMPTY")
        self.model_name = model_name
        self.messages = []
        self.tools = []

    def start_session(self, system_prompt: str, tool_declaration: Any) -> None:
        # Convert Gemini tool declaration format to OpenAI tool format
        openai_tool = {
            "type": "function",
            "function": {
                "name": tool_declaration.name,
                "description": tool_declaration.description,
                "parameters": self._convert_parameters(tool_declaration.parameters)
            }
        }
        self.tools = [openai_tool]
        self.messages = [
            {"role": "system", "content": system_prompt}
        ]

    def _convert_parameters(self, params: Any) -> Dict[str, Any]:
        if not params:
            return {"type": "object", "properties": {}}

        # The Gemini SDK stores FunctionDeclaration.parameters as a proto-plus
        # Schema object, NOT the plain dict that was passed in. Handing that
        # straight to the OpenAI client fails with
        # "Object of type Schema is not JSON serializable", so normalize any
        # non-dict (proto) value into a plain JSON-serializable dict first.
        if not isinstance(params, dict):
            params = self._proto_to_dict(params)

        # Gemini uses uppercase JSON-Schema types (OBJECT/STRING/NUMBER) while
        # OpenAI/vLLM expect lowercase. Lowercase every "type" recursively so
        # nested properties/items are covered too.
        return self._normalize_types(params)

    @staticmethod
    def _proto_to_dict(params: Any) -> Dict[str, Any]:
        # proto-plus messages expose a classmethod to_dict; fall back to the
        # protobuf json_format helper on the underlying _pb message.
        try:
            return type(params).to_dict(params)
        except Exception:
            from google.protobuf.json_format import MessageToDict
            return MessageToDict(getattr(params, "_pb", params))

    def _normalize_types(self, node: Any) -> Any:
        if isinstance(node, dict):
            return {
                k: (v.lower() if k == "type" and isinstance(v, str)
                    else self._normalize_types(v))
                for k, v in node.items()
            }
        if isinstance(node, list):
            return [self._normalize_types(item) for item in node]
        return node

    async def send_user_message(self, message: str) -> Dict[str, Any]:
        self.messages.append({"role": "user", "content": message})
        return await self._get_completion()

    async def send_tool_response(self, tool_name: str, tool_call_id: Optional[str], result: str) -> Dict[str, Any]:
        self.messages.append({
            "role": "tool",
            "tool_call_id": tool_call_id or "call_unassigned",
            "name": tool_name,
            "content": result
        })
        return await self._get_completion()

    async def _get_completion(self) -> Dict[str, Any]:
        try:
            # Call the OpenAI endpoint exposed by vLLM
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=self.messages,
                tools=self.tools,
                tool_choice="auto"
            )
        except Exception as e:
            logger.error(f"Error calling local vLLM endpoint: {e}")
            raise

        message = response.choices[0].message
        
        # Append the assistant's message to maintain history for multi-turn tool calling
        self.messages.append(message)

        text = message.content
        tool_calls = []
        
        if message.tool_calls:
            for tc in message.tool_calls:
                # Parse arguments which are returned as a string by OpenAI
                args = {}
                if tc.function.arguments:
                    try:
                        args = json.loads(tc.function.arguments)
                    except json.JSONDecodeError:
                        logger.warning(f"Could not parse tool call arguments: {tc.function.arguments}")
                
                tool_calls.append({
                    "id": tc.id,
                    "name": tc.function.name,
                    "arguments": args
                })

        return {
            "text": text,
            "tool_calls": tool_calls
        }


def get_backend(backend_name: str, vllm_url: Optional[str] = None, vllm_model: Optional[str] = None) -> LLMBackend:
    if backend_name.lower() == "vllm":
        url = vllm_url or os.getenv("VLLM_API_URL", "http://localhost:8001/v1")
        model = vllm_model or os.getenv("VLLM_MODEL", "qwen2.5:3b")
        return VLLMBackend(base_url=url, model_name=model)
    else:
        return GeminiBackend()
