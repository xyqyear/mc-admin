import React, { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { useArchiveDownload, useCreateArchive } from '@/features/archives/commands'
import ArchiveSelectionDialog from '@/features/archives/ui/ArchiveSelectionDialog'
import PopulateProgressDialog from '@/features/archives/ui/PopulateProgressDialog'
import { usePopulateServer } from '@/features/servers/commands'
import { useTask } from '@/features/tasks/queries'
import { getErrorMessage } from '@/shared/http/api'
import { useRenameFile } from './commands'
import type { FileItem } from './contracts'
import { RenameDialog, CompressionConfirmDialog, CompressionResultDialog } from './components/dialogs/index'

export function useFileRename(id: string) {
  const renameFileMutation = useRenameFile(id)
  const [renamingFile, setRenamingFile] = useState<FileItem | null>(null)

  const handleRenameSubmit = (newName: string) => {
    if (!renamingFile) return
    renameFileMutation.mutate({
      old_path: renamingFile.path,
      new_name: newName
    })
    setRenamingFile(null)
  }

  return {
    open: setRenamingFile,
    dialog: (
      <RenameDialog
        open={!!renamingFile}
        onCancel={() => setRenamingFile(null)}
        onSubmit={handleRenameSubmit}
        initialName={renamingFile?.name}
        confirmLoading={renameFileMutation.isPending}
      />
    ),
  }
}

export function useArchiveReplacement(id: string) {
  const populateServerMutation = usePopulateServer()
  const [isArchiveDialogOpen, setIsArchiveDialogOpen] = useState(false)
  const [populateTaskId, setPopulateTaskId] = useState<string | null>(null)

  const handleArchiveSelect = async (filename: string) => {
    setIsArchiveDialogOpen(false)
    try {
      const result = await populateServerMutation.mutateAsync({
        serverId: id,
        archiveFilename: filename,
      })
      setPopulateTaskId(result.task_id)
    } catch (error) {
      toast.error(`文件替换失败: ${getErrorMessage(error, '未知错误')}`)
    }
  }

  const closePopulate = () => setPopulateTaskId(null)

  return {
    open: () => setIsArchiveDialogOpen(true),
    isPending: populateServerMutation.isPending,
    dialog: <>
      <ArchiveSelectionDialog
        open={isArchiveDialogOpen}
        onCancel={() => setIsArchiveDialogOpen(false)}
        onSelect={handleArchiveSelect}
        title="选择压缩包文件"
        description="选择要用于替换服务器文件的压缩包文件"
        selectButtonText="替换服务器文件"
        selectButtonType="danger"
      />

      <PopulateProgressDialog
        open={!!populateTaskId}
        taskId={populateTaskId}
        serverId={id}
        onClose={closePopulate}
        onComplete={closePopulate}
      />
    </>,
  }
}

export function useFileCompression(id: string, currentPath: string, serverName: string) {
  const { downloadFile: downloadArchiveFile } = useArchiveDownload()
  const createArchiveMutation = useCreateArchive()
  const [compression, setCompression] = useState<FileItem | 'server' | null>(null)
  const [compressionResult, setCompressionResult] = useState<{ filename: string, message: string } | null>(null)
  const [compressionTaskId, setCompressionTaskId] = useState<string | null>(null)
  const compressionSubmitting = React.useRef(false)
  const { data: compressionTask, resultReady: compressionResultReady } = useTask(compressionTaskId || '')
  const compressionFile = compression === 'server' ? null : compression

  useEffect(() => {
    if (!compressionTask || !compressionTaskId || !compressionResultReady) return

    if (compressionTask.status === 'completed' && compressionTask.result) {
      setCompressionResult({
        filename: compressionTask.result.filename as string,
        message: '压缩完成'
      })
      setCompression(null)
      setCompressionTaskId(null)
    } else if (compressionTask.status === 'failed') {
      toast.error(`压缩失败: ${compressionTask.error}`)
      setCompressionTaskId(null)
    } else if (compressionTask.status === 'cancelled') {
      toast.info('压缩任务已取消')
      setCompressionTaskId(null)
    }
  }, [compressionTask, compressionTaskId, compressionResultReady])

  const closeCompression = () => {
    setCompression(null)
    setCompressionTaskId(null)
  }

  const handleCompressionConfirm = async () => {
    if (!compression || compressionSubmitting.current || compressionTaskId) return
    compressionSubmitting.current = true

    try {
      const result = await createArchiveMutation.mutateAsync({
        server_id: id,
        path: compression === 'server' ? null : compression.path
      })
      setCompressionTaskId(result.task_id)
    } catch (error) {
      toast.error(`压缩失败: ${getErrorMessage(error, '未知错误')}`)
    } finally {
      compressionSubmitting.current = false
    }
  }

  const handleDownloadCompressed = async () => {
    if (!compressionResult) return
    try {
      await downloadArchiveFile(`/${compressionResult.filename}`, compressionResult.filename)
    } catch (error) {
      toast.error(`下载失败: ${getErrorMessage(error, '未知错误')}`)
    }
  }

  return {
    open: setCompression,
    isPending: createArchiveMutation.isPending,
    dialog: <>
      <CompressionConfirmDialog
        open={!!compression}
        onCancel={closeCompression}
        onOk={handleCompressionConfirm}
        confirmLoading={createArchiveMutation.isPending || (!!compressionTaskId && !compressionTask)}
        task={compressionTask}
        selectedFile={compressionFile}
        currentPath={currentPath}
        compressionType={compression === 'server' ? 'server' : compressionFile?.type === 'directory' ? 'folder' : 'file'}
        serverName={serverName}
      />

      <CompressionResultDialog
        open={!!compressionResult}
        onCancel={() => setCompressionResult(null)}
        archiveFilename={compressionResult?.filename || ''}
        message={compressionResult?.message || ''}
        onDownload={handleDownloadCompressed}
        downloadLoading={false}
      />
    </>,
  }
}
