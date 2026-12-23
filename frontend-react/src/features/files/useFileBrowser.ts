import { useCreateArchive, useArchiveDownload } from '@/features/archives/commands';
import { usePopulateServer } from '@/features/servers/commands';
import { useTask } from '@/features/tasks/queries';
import { useServerInfo } from '@/features/servers/queries';
import { useConfirm } from '@/shared/hooks/useConfirm'
import React, { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { useCreateFile, useDeleteFile, useRenameFile, useRestoreFileOwnership, useFileDownload } from '@/features/files/commands';
import { useDirectoryDownload } from '@/features/files/useDirectoryDownload'
import { includesFilePath } from '@/features/files/selection'
import type { DirectoryDownloadRequest } from '@/features/files/components/dialogs/DirectoryDownloadDialog'
import type { FileSearchBoxRef } from '@/features/files/components/FileSearchBox'
import type { FileItem } from '@/features/files/contracts'
import { useFileList } from '@/features/files/queries'
import { searchFiles } from '@/features/files/search'
import { useFileNavigation } from '@/features/files/useFileNavigation'
import { usePageDragUpload } from '@/shared/hooks/usePageDragUpload'
import { useQueryClient } from '@tanstack/react-query'
import { queryKeys } from '@/shared/http/api'
import { openFileUpload } from '@/features/tasks/uploads'

export function useFileBrowser(id: string | undefined) {
  const queryClient = useQueryClient()
  const { confirm, confirmDialog } = useConfirm()
  const { data: serverInfo, refetch: refetchServerInfo } = useServerInfo(id || "")
  const hasServerInfo = !!serverInfo

  const [selection, setSelection] = useState<{ identity: string; paths: string[] }>({ identity: '', paths: [] })
  const navigation = useFileNavigation(() => setSelection({ identity: '', paths: [] }))
  const { currentPath, searchQuery, useRegex, updatePath } = navigation
  const selectionIdentity = JSON.stringify([id, currentPath, searchQuery, useRegex])
  if (selection.identity !== selectionIdentity) setSelection({ identity: selectionIdentity, paths: [] })
  const selectedFiles = selection.identity === selectionIdentity ? selection.paths : []
  const setSelectedFiles = (paths: string[]) => setSelection({ identity: selectionIdentity, paths })
  const handleBatchDeleted = (paths: string[]) => setSelection(previous => previous.identity === selectionIdentity
    ? { ...previous, paths: previous.paths.filter(path => !paths.some(root => includesFilePath(root, path))) }
    : previous)

  const { data: fileData, isLoading: isLoadingFiles, isFetching: isFetchingFiles, error: filesError, refetch } = useFileList(id, currentPath)

  const filteredFileData = React.useMemo(() => {
    if (!fileData?.items || !searchQuery.trim()) {
      return fileData
    }
    const filteredItems = searchFiles(fileData.items, searchQuery, useRegex)
    return { ...fileData, items: filteredItems }
  }, [fileData, searchQuery, useRegex])
  const { downloadFile } = useFileDownload(id);
  const directoryDownload = useDirectoryDownload(id || '')
  const [directoryRequest, setDirectoryRequest] = useState<{ serverId: string; request: DirectoryDownloadRequest } | null>(null)
  const directoryDownloadRequest = directoryRequest && directoryRequest.serverId === id ? directoryRequest.request : null
  const setDirectoryDownloadRequest = (request: DirectoryDownloadRequest | null) => setDirectoryRequest(request && id ? { serverId: id, request } : null)

  const createFileMutation = useCreateFile(id)
  const deleteFileMutation = useDeleteFile(id)
  const renameFileMutation = useRenameFile(id)
  const restoreOwnershipMutation = useRestoreFileOwnership(id)
  const populateServerMutation = usePopulateServer()
  const { downloadFile: downloadArchiveFile } = useArchiveDownload();
  const createArchiveMutation = useCreateArchive()

  const [isCreateDialogOpen, setIsCreateDialogOpen] = useState(false)
  const [renamingFile, setRenamingFile] = useState<FileItem | null>(null)
  const [pageSize, setPageSize] = useState(20)
  const [currentPage, setCurrentPage] = useState(1)

  const [isArchiveDialogOpen, setIsArchiveDialogOpen] = useState(false)
  const [populateTaskId, setPopulateTaskId] = useState<string | null>(null)

  const [compression, setCompression] = useState<FileItem | 'server' | null>(null)
  const [compressionResult, setCompressionResult] = useState<{ filename: string, message: string } | null>(null)
  const [compressionTaskId, setCompressionTaskId] = useState<string | null>(null)
  const compressionSubmitting = React.useRef(false)
  const [ownershipTaskId, setOwnershipTaskId] = useState<string | null>(null)

  const { data: compressionTask, resultReady: compressionResultReady } = useTask(compressionTaskId || '')
  const { data: ownershipTask, resultReady: ownershipResultReady } = useTask(ownershipTaskId || '')

  const [isDeepSearchDialogOpen, setIsDeepSearchDialogOpen] = useState(false)
  const searchBoxRef = React.useRef<FileSearchBoxRef>(null)

  const { isDragging, isScanning } = usePageDragUpload({
    onFileDrop: (files) => {
      if (id) openFileUpload(id, currentPath, files)
      toast.info(`已选择 ${files.length} 个文件，请确认上传`)
    },
    onError: (errorMessage) => {
      toast.error(errorMessage)
    },
    allowDirectories: true
  })

  React.useEffect(() => {
    setCurrentPage(1)
  }, [currentPath])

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

  useEffect(() => {
    if (!ownershipTask || !ownershipTaskId || !ownershipResultReady) return

    if (ownershipTask.status === 'completed') {
      const uid = ownershipTask.result?.uid
      const gid = ownershipTask.result?.gid
      const owner = typeof uid === 'number' && typeof gid === 'number'
        ? `为 ${uid}:${gid}`
        : ''
      toast.success(`文件所有权已修复${owner}`)
      setOwnershipTaskId(null)
    } else if (ownershipTask.status === 'failed') {
      toast.error(`修复文件所有权失败: ${ownershipTask.error || '未知错误'}`)
      setOwnershipTaskId(null)
    } else if (ownershipTask.status === 'cancelled') {
      toast.info('文件所有权修复已取消')
      setOwnershipTaskId(null)
    }
  }, [ownershipTask, ownershipTaskId, ownershipResultReady])

  React.useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key === 'f') {
        event.preventDefault()
        searchBoxRef.current?.focus()
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [])

  const handleFileDelete = (file: FileItem) => {
    if (id) deleteFileMutation.mutate(file.path)
  }

  const handleFileDownload = (file: FileItem) => {
    if (file.type === 'directory') {
      if (directoryDownload.supported) setDirectoryDownloadRequest({ paths: [file.path], basePath: currentPath })
      return
    }
    if (id) downloadFile(file.path, file.name)
  }

  const handleRenameSubmit = (newName: string) => {
    if (!renamingFile || !id) return
    renameFileMutation.mutate({
      old_path: renamingFile.path,
      new_name: newName
    })
    setRenamingFile(null)
  }

  const handleFolderOpen = (folder: FileItem) => {
    if (folder.type === 'directory') updatePath(folder.path)
  }

  const handleNavigateToPath = (path: string) => updatePath(path)

  const handleCreateFile = (values: { fileType: string; fileName: string }) => {
    if (!id) return
    createFileMutation.mutate({
      name: values.fileName,
      type: values.fileType as 'file' | 'directory',
      path: currentPath
    })
    setIsCreateDialogOpen(false)
  }

  const handleRefresh = async () => {
    try {
      await Promise.all([
        refetch({ throwOnError: true }),
        refetchServerInfo({ throwOnError: true }),
        queryClient.invalidateQueries({ queryKey: queryKeys.snapshots.rules(id || '') }, { throwOnError: true }),
      ])
      toast.success('刷新成功')
    } catch {
      toast.error('刷新失败')
    }
  }

  const handleArchiveSelect = async (filename: string) => {
    setIsArchiveDialogOpen(false)
    if (!id) return
    try {
      const result = await populateServerMutation.mutateAsync({
        serverId: id,
        archiveFilename: filename,
      })
      setPopulateTaskId(result.task_id)
    } catch (error: any) {
      toast.error(`文件替换失败: ${error.message || '未知错误'}`)
    }
  }

  const closePopulate = () => setPopulateTaskId(null)

  const closeCompression = () => {
    setCompression(null)
    setCompressionTaskId(null)
  }

  const handleCompressionConfirm = async () => {
    if (!id || !compression || compressionSubmitting.current || compressionTaskId) return
    compressionSubmitting.current = true

    try {
      const result = await createArchiveMutation.mutateAsync({
        server_id: id,
        path: compression === 'server' ? null : compression.path
      })
      setCompressionTaskId(result.task_id)
    } catch (error: any) {
      toast.error(`压缩失败: ${error.message || '未知错误'}`)
    } finally {
      compressionSubmitting.current = false
    }
  }

  const handleDownloadCompressed = async () => {
    if (!compressionResult) return
    try {
      await downloadArchiveFile(`/${compressionResult.filename}`, compressionResult.filename)
    } catch (error: any) {
      toast.error(`下载失败: ${error.message || '未知错误'}`)
    }
  }

  const parentPath = currentPath.split('/').slice(0, -1).join('/') || '/'
  const handleNavigateToParent = () => handleNavigateToPath(parentPath)

  const handleReplaceServerFiles = () => setIsArchiveDialogOpen(true)

  const handleRestoreOwnership = () => {
    confirm({
      title: '修复文件所有权',
      description: '将递归修改该服务器全部文件的 UID/GID，使其与服务器根目录一致。确定继续吗？',
      confirmText: '开始修复',
      cancelText: '取消',
      variant: 'destructive',
      onConfirm: async () => {
        if (id) {
          const result = await restoreOwnershipMutation.mutateAsync()
          setOwnershipTaskId(result.task_id)
        }
      },
    })
  }

  const handleDeepSearchNavigate = (path: string, query?: string, regex?: boolean) => {
    setIsDeepSearchDialogOpen(false)
    navigation.navigateSearchResult(path, query, regex)
  }

  return {
    filesError,
    fileData,
    isDragging,
    isScanning,
    hasServerInfo,
    serverInfo,
    currentPath,
    parentPath,
    selectedFiles,
    isFetchingFiles,
    createArchiveMutation,
    populateServerMutation,
    restoreOwnershipMutation,
    ownershipTask,
    handleNavigateToParent,
    handleRefresh,
    handleUpload: () => { if (id) openFileUpload(id, currentPath) },
    setIsCreateDialogOpen,
    handleBatchDeleted,
    directoryDownloadRequest,
    setDirectoryDownloadRequest,
    directoryDownloadReason: directoryDownload.reason,
    handleCompressServer: () => setCompression('server'),
    handleReplaceServerFiles,
    handleRestoreOwnership,
    handleNavigateToPath,
    searchBoxRef,
    navigation,
    setIsDeepSearchDialogOpen,
    filteredFileData,
    isLoadingFiles,
    setSelectedFiles,
    currentPage,
    pageSize,
    setCurrentPage,
    setPageSize,
    handleFileDelete,
    handleFileDownload,
    handleFolderOpen,
    handleCompress: (file: FileItem) => setCompression(file),
    isCreateDialogOpen,
    handleCreateFile,
    createFileMutation,
    setRenamingFile,
    handleRenameSubmit,
    renamingFile,
    renameFileMutation,
    isArchiveDialogOpen,
    setIsArchiveDialogOpen,
    handleArchiveSelect,
    populateTaskId,
    closePopulate,
    compression,
    closeCompression,
    handleCompressionConfirm,
    compressionTask,
    compressionTaskId,
    setCompressionResult,
    compressionResult,
    handleDownloadCompressed,
    isDeepSearchDialogOpen,
    handleDeepSearchNavigate,
    confirmDialog
  }
}
