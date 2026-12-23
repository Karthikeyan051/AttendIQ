/**
 * Qwen AI Chat page — natural language Q&A over attendance data with SSE streaming.
 */
import { useState, useRef, useEffect, useCallback } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import { Send, Bot, User, Sparkles } from 'lucide-react'
import { useStore } from '../store'
import { API_BASE } from '../lib/api'
import type { ChatMessage } from '../types'

function MessageBubble({ msg }: { msg: ChatMessage & { streaming?: boolean } }) {
  const isAI = msg.role === 'assistant'
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className={`flex gap-3 ${isAI ? '' : 'flex-row-reverse'}`}
    >
      {/* Avatar */}
      <div className={`shrink-0 w-8 h-8 rounded-lg flex items-center justify-center ${
        isAI ? 'bg-state-confirmed/10 text-state-confirmed' : 'bg-accent/10 text-accent'
      }`}>
        {isAI
          ? <Bot size={15} />
          : <User size={15} />}
      </div>

      {/* Bubble */}
      <div className={`max-w-[75%] rounded-xl px-4 py-3 text-sm leading-relaxed ${
        isAI
          ? 'bg-bg-card border border-bg-border text-slate-200'
          : 'bg-accent text-white'
      } ${(msg as any).streaming ? 'streaming-cursor' : ''}`}>
        {msg.content || <span className="text-slate-500 italic">...</span>}
      </div>
    </motion.div>
  )
}

export default function ChatPage() {
  const { messages, addMessage, appendToLastMessage, chatStreaming, setChatStreaming } = useStore()
  const [input, setInput] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)

  // Auto-scroll
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const sendMessage = useCallback(async () => {
    if (!input.trim() || chatStreaming) return
    const text = input.trim()
    setInput('')

    const userMsg: ChatMessage = {
      id: `u-${Date.now()}`,
      role: 'user',
      content: text,
      timestamp: new Date().toISOString(),
    }
    addMessage(userMsg)

    // Placeholder AI message
    const aiMsg: ChatMessage = {
      id: `a-${Date.now()}`,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
    }
    addMessage(aiMsg)
    setChatStreaming(true)

    try {
      const res = await fetch(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, include_context: true }),
      })

      const reader = res.body?.getReader()
      const decoder = new TextDecoder()
      if (!reader) throw new Error('No response body')

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = decoder.decode(value)
        for (const line of chunk.split('\n')) {
          if (!line.startsWith('data: ')) continue
          const data = line.slice(6)
          if (data === '[DONE]') break
          // Unescape newlines that were escaped for SSE
          appendToLastMessage(data.replace(/\\n/g, '\n'))
        }
      }
    } catch (err) {
      appendToLastMessage('\n\n⚠️ Connection error — is the backend running?')
    } finally {
      setChatStreaming(false)
    }
  }, [input, chatStreaming, addMessage, appendToLastMessage, setChatStreaming])

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendMessage() }
  }

  const generateSummary = useCallback(async () => {
    if (chatStreaming) return
    const aiMsg: ChatMessage = {
      id: `s-${Date.now()}`,
      role: 'assistant',
      content: '',
      timestamp: new Date().toISOString(),
    }
    addMessage(aiMsg)
    setChatStreaming(true)

    try {
      const res = await fetch(`${API_BASE}/api/chat/summary`, { method: 'POST' })
      const reader = res.body?.getReader()
      const decoder = new TextDecoder()
      if (!reader) return

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        const chunk = decoder.decode(value)
        for (const line of chunk.split('\n')) {
          if (!line.startsWith('data: ')) continue
          const data = line.slice(6)
          if (data === '[DONE]') break
          appendToLastMessage(data.replace(/\\n/g, '\n'))
        }
      }
    } finally {
      setChatStreaming(false)
    }
  }, [chatStreaming, addMessage, appendToLastMessage, setChatStreaming])

  return (
    <div className="h-full flex flex-col">
      {/* Header */}
      <div className="flex items-center gap-3 px-6 py-3 border-b border-bg-border bg-bg-surface shrink-0">
        <div className="w-8 h-8 rounded-lg bg-state-confirmed/10 flex items-center justify-center">
          <div className="w-3 h-3 rounded-full bg-state-confirmed animate-pulse" />
        </div>
        <div>
          <div className="text-sm font-semibold text-white">Qwen Attendance Assistant</div>
          <div className="text-xs text-slate-500">Qwen 2.5 · RTX 5050 · Local</div>
        </div>
        <div className="flex-1" />
        <button
          onClick={generateSummary}
          disabled={chatStreaming}
          className="flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-medium bg-bg-card border border-bg-border text-state-confirmed hover:bg-state-confirmed/10 transition-colors disabled:opacity-40"
        >
          <Sparkles size={12} /> Generate Session Summary
        </button>
      </div>

      {/* Messages */}
      <div className="flex-1 overflow-y-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-4 text-center">
            <div className="w-16 h-16 rounded-2xl bg-state-confirmed/10 flex items-center justify-center">
              <Bot size={28} className="text-state-confirmed" />
            </div>
            <div>
              <div className="text-white font-semibold mb-1">Ask about attendance</div>
              <div className="text-slate-500 text-sm max-w-sm">
                Ask who is present, how long someone has been here, who took breaks, or generate a session summary.
              </div>
            </div>
            {/* Quick prompts */}
            <div className="flex flex-wrap gap-2 justify-center mt-2">
              {[
                'Who is present right now?',
                'How many people attended today?',
                'Who took the most breaks?',
                'Generate a summary report',
              ].map((prompt) => (
                <button
                  key={prompt}
                  onClick={() => { setInput(prompt); }}
                  className="px-3 py-1.5 rounded-lg text-xs bg-bg-card border border-bg-border text-slate-300 hover:border-state-confirmed hover:text-state-confirmed transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}

        <AnimatePresence>
          {messages.map((msg, i) => (
            <MessageBubble
              key={msg.id}
              msg={{ ...msg, streaming: chatStreaming && i === messages.length - 1 } as any}
            />
          ))}
        </AnimatePresence>
        <div ref={bottomRef} />
      </div>

      {/* Input */}
      <div className="px-6 py-4 border-t border-bg-border bg-bg-surface shrink-0">
        <div className="flex gap-3 items-end">
          <textarea
            rows={1}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Ask about attendance..."
            disabled={chatStreaming}
            className="flex-1 resize-none bg-bg-card border border-bg-border rounded-xl px-4 py-3 text-sm text-white placeholder-slate-500 focus:outline-none focus:border-accent disabled:opacity-50 max-h-32"
            style={{ scrollbarWidth: 'thin' }}
          />
          <motion.button
            whileTap={{ scale: 0.92 }}
            onClick={sendMessage}
            disabled={!input.trim() || chatStreaming}
            className="w-10 h-10 rounded-xl bg-state-confirmed flex items-center justify-center text-black hover:bg-state-confirmed/90 disabled:opacity-40 disabled:cursor-not-allowed transition-colors shrink-0"
          >
            <Send size={15} />
          </motion.button>
        </div>
        <div className="text-xs text-slate-600 mt-2 ml-1">
          Enter to send · Shift+Enter for new line
        </div>
      </div>
    </div>
  )
}

