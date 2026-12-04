import { motion } from "framer-motion"
import { useEffect, useState } from "react"

export function TextThree({ text, speed = 100 }) {
  const [displayText, setDisplayText] = useState("")

  useEffect(() => {
    let currentIndex = 0
    setDisplayText("")

    const intervalId = window.setInterval(() => {
      if (currentIndex >= text.length) {
        window.clearInterval(intervalId)
        return
      }
      currentIndex += 1
      setDisplayText(text.slice(0, currentIndex))
    }, speed)

    return () => window.clearInterval(intervalId)
  }, [speed, text])

  return (
    <motion.span
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ duration: 0.5 }}
      aria-label={text}
    >
      {displayText}
    </motion.span>
  )
}
