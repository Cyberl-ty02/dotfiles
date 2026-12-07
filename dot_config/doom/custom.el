;;; custom.el -*- lexical-binding: t; -*-

;; Small, reusable editing preferences carried over from the previous editor.
;; Doom continues to own package pins, module defaults, clipboard integration,
;; undo history, and key bindings so upstream upgrades remain uncomplicated.
(setq display-line-numbers-type 'relative
      confirm-kill-emacs nil
      delete-by-moving-to-trash t
      evil-split-window-below t
      evil-vsplit-window-right t)

(setq-default indent-tabs-mode nil
              tab-width 2)

(global-hl-line-mode 1)

;; Let Neomacs expose its local server where the implementation supports it.
;; Linux sessions retain their existing service and daemon policy.
(when (featurep :system 'windows)
  (require 'server)
  (unless (server-running-p)
    (server-start)))
