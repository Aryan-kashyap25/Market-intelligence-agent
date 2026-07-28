import asyncio
import json
from typing import Any

from crewai.llms.base_llm import BaseLLM
from langchain_core.utils.function_calling import convert_to_openai_tool
from langchain_openai import ChatOpenAI
from pydantic import BaseModel


class OpenRouterCrewLLM(BaseLLM):
    """Keep CrewAI's tool execution loop around the shared LangChain chat model."""

    def __init__(self, chat: ChatOpenAI):
        super().__init__(model=chat.model_name, provider="openrouter")
        self.chat = chat

    def supports_function_calling(self) -> bool:
        return True

    def supports_stop_words(self) -> bool:
        return False

    def call(
        self,
        messages: str | list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        callbacks: list[Any] | None = None,
        available_functions: dict[str, Any] | None = None,
        from_task: Any = None,
        from_agent: Any = None,
        response_model: type[BaseModel] | None = None,
    ) -> Any:
        if response_model is not None and not tools:
            # The free primary model supports tool schemas, so use function calling for structured output.
            structured = self.chat.with_structured_output(response_model, method="function_calling")
            return structured.invoke(messages)

        output_tool_name = "submit_structured_response"
        if response_model is not None:
            output_tool = convert_to_openai_tool(response_model)
            output_tool["function"]["name"] = output_tool_name
            output_tool["function"]["description"] = "Submit the final structured response when no further tools are needed."
            tools = [*(tools or []), output_tool]

        chat = self.chat.bind_tools(tools) if tools else self.chat
        response = chat.invoke(messages)
        self._track_token_usage_internal(response.usage_metadata or {})

        tool_calls = response.tool_calls
        if response_model is not None:
            tool_calls = [call for call in tool_calls if call["name"] != output_tool_name]
            if not tool_calls:
                for call in response.tool_calls:
                    if call["name"] == output_tool_name:
                        return response_model.model_validate(call["args"])
        if tool_calls and not available_functions:
            return [
                {
                    "id": call["id"],
                    "type": "function",
                    "function": {"name": call["name"], "arguments": json.dumps(call["args"])},
                }
                for call in tool_calls
            ]
        if available_functions:
            for tool_call in tool_calls:
                result = self._handle_tool_execution(
                    tool_call["name"], tool_call["args"], available_functions, from_task, from_agent
                )
                if result is not None:
                    return result

        return self._validate_structured_output(response.text, response_model)

    async def acall(self, *args: Any, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self.call, *args, **kwargs)
