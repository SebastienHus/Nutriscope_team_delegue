"""
Conversation multi-tours avec mémoire courte (TP 21), en LangChain / LangGraph.

``Assistant.ask`` répond à **une** question : il ne se souvient de rien. ``Conversation`` garde les
derniers échanges et les redonne au modèle à chaque question, pour que « pourquoi ? » ou « et en
bio ? » aient un sens.

    conversation = Conversation(Assistant.from_env())
    conversation.ask("Le Nutella est-il bon ?")
    conversation.ask("Propose mieux")            # le modèle voit l'échange précédent

Briques LangChain / LangGraph :

- l'état de la conversation est un ``MessagesState`` de LangGraph : une liste de messages LangChain
  (``HumanMessage`` / ``AIMessage``), fusionnée par le réducteur ``add_messages`` ;
- il est sauvegardé par un *checkpointer* (``InMemorySaver``), une conversation par ``thread_id`` :
  c'est la « persistance » que LangChain recommande pour la mémoire à court terme ;
- la mémoire **courte** est faite par ``trim_messages`` : seuls les ``max_exchanges`` derniers
  échanges sont gardés, les plus anciens sont **supprimés** de l'état (``RemoveMessage``).

Le graphe n'a qu'un nœud, ``assistant``, qui appelle ``Assistant.ask`` : la boucle d'outils (refus
médical, scanner, revue des chiffres...) n'est pas réécrite. LangGraph ne gère que l'état.

Pourquoi une mémoire courte : le contexte de llama.cpp est de 4 096 tokens (prompt système + outils
+ résultats) ; une mémoire sans limite finirait par couper les réponses. On garde la question et le
**texte final** de l'assistant, pas les messages d'outil (trop longs) ; seule une note
``[Produits vus : nom (code)]`` y est ajoutée, pour que « propose mieux » retrouve le code-barres. Supprimer les anciens messages
de l'état, et pas seulement ne pas les envoyer, c'est aussi garder le moins de données possible (RGPD).

Ce qui n'est pas dans l'état sauvegardé : la réponse complète (``AssistantAnswer`` : outils, tokens,
latence). Ce n'est pas une donnée de conversation, et LangGraph refusera bientôt de relire un type
Python non déclaré depuis un checkpoint. Elle est rendue par ``ask`` et écrite dans le journal.

Écartés : ``InMemoryChatMessageHistory`` et ``RunnableWithMessageHistory`` (dépréciés dans
langchain-core 1.8, qui renvoie vers la persistance de LangGraph) ; ``create_agent`` de ``langchain``
(il faudrait réécrire toute la boucle d'outils).
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage, BaseMessage, RemoveMessage, HumanMessage, trim_messages
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph

from .journal import DEFAULT_LOG, log_exchange

MAX_EXCHANGES = 3


def keep_last_exchanges(messages: list[BaseMessage], max_exchanges: int) -> list[BaseMessage]:
    """Les ``max_exchanges`` derniers échanges (2 messages chacun : question, puis réponse)."""
    return trim_messages(
        messages,
        max_tokens=2 * max_exchanges,   # limite exprimée dans l'unité de token_counter
        token_counter=len,              # on compte des messages, pas des tokens
        strategy="last",                # on garde les plus récents
        start_on="human",               # jamais une réponse sans sa question
    )


MAX_REMEMBERED_PRODUCTS = 3


def remembered_text(answer) -> str:
    """Texte de l'assistant gardé en mémoire : sa réponse, plus une note ``[Produits vus : nom (code)]``.

    Les messages d'outil ne sont pas gardés (trop longs) ; sans cette note, le code-barres rendu par
    chercher_produit serait perdu au tour suivant, et le modèle inventerait un code de mémoire pour
    « propose mieux ». La note ne contient que nom et code : quelques tokens, aucune valeur nutritionnelle.
    """
    seen: dict[str, str] = {}
    for trace in answer.tool_calls:
        if trace.result.get("statut") != "ok":
            continue
        for product in trace.result.get("produits") or []:
            if product.get("code"):
                seen.setdefault(product["code"], product.get("nom") or "sans nom")
    if not seen:
        return answer.text
    note = ", ".join(f"{name} (code {code})" for code, name in list(seen.items())[:MAX_REMEMBERED_PRODUCTS])
    return f"{answer.text}\n[Produits vus : {note}]"


class Conversation:
    def __init__(self, assistant, max_exchanges: int = MAX_EXCHANGES, log_path: Path | None = DEFAULT_LOG):
        self.assistant = assistant
        self.max_exchanges = max_exchanges
        self.log_path = log_path                      # None : pas de journal (tests)
        self.checkpointer = InMemorySaver()           # en mémoire : perdue à l'arrêt du processus
        self.thread_id = str(uuid.uuid4())            # une conversation = un fil
        self._last_answer = None                      # réponse complète du dernier tour (hors état)

        builder = StateGraph(MessagesState)
        builder.add_node("assistant", self._answer)
        builder.add_edge(START, "assistant")
        builder.add_edge("assistant", END)
        self.graph = builder.compile(checkpointer=self.checkpointer)

    @property
    def config(self) -> RunnableConfig:
        return {"configurable": {"thread_id": self.thread_id}}

    def _answer(self, state: MessagesState, config: RunnableConfig) -> dict[str, Any]:
        """Nœud du graphe : la dernière question, avec l'historique déjà borné, passe à l'assistant."""
        *history, question = state["messages"]
        image = config["configurable"].get("image")
        answer = self.assistant.ask(question.content, image=image, history=history)
        self._last_answer = answer

        if answer.outcome.startswith("error"):
            # Service indisponible : sa réponse générique n'apprend rien au modèle, on oublie la question
            return {"messages": [RemoveMessage(id=question.id)]}

        reply = AIMessage(remembered_text(answer))
        kept = {message.id for message in keep_last_exchanges([*history, question, reply], self.max_exchanges)}
        forgotten = [RemoveMessage(id=message.id) for message in [*history, question] if message.id not in kept]
        return {"messages": [*forgotten, reply]}

    def history(self) -> list[BaseMessage]:
        """Messages gardés en mémoire, du plus ancien au plus récent (déjà bornés)."""
        return self.graph.get_state(self.config).values.get("messages", [])

    def ask(self, question: str, image: Any = None):
        """Pose la question avec l'historique. Un échange en erreur (service indisponible) n'est pas
        retenu, mais il est quand même journalisé."""
        config = {"configurable": {**self.config["configurable"], "image": image}}
        self.graph.invoke({"messages": [HumanMessage(question)]}, config=config)
        answer = self._last_answer
        if self.log_path is not None:
            log_exchange(answer, self.log_path)
        return answer

    def reset(self) -> None:
        """Oublie la conversation : le fil est effacé du checkpointer."""
        self.checkpointer.delete_thread(self.thread_id)
