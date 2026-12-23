import React from 'react'
import { FileSnapshotRecovery } from './components/FileSnapshotRecovery'
import { Folder, Search } from 'lucide-react'
import { useFileEditor } from './useFileEditor'
import { useParams } from 'react-router'

import { Card, CardContent } from '@/shared/ui/card'
import { Button } from '@/shared/ui/button'
import { Alert, AlertTitle, AlertDescription } from '@/shared/ui/alert'

import PageHeader from '@/shared/layout/PageHeader'
import ArchiveSelectionDialog from '@/features/archives/ui/ArchiveSelectionDialog'
import PopulateProgressDialog from '@/features/archives/ui/PopulateProgressDialog'
import DragDropOverlay from '@/shared/components/DragDropOverlay'
import {
  CreateDialog,
  RenameDialog,
  FileEditDialog,
  FileDiffDialog,
  CompressionConfirmDialog,
  CompressionResultDialog,
  FileDeepSearchDialog
} from '@/features/files/components/dialogs/index'
import { useFileBrowser } from '@/features/files/useFileBrowser'
import FileTable from '@/features/files/components/FileTable'
import FileToolbar from '@/features/files/components/FileToolbar'
import { FileBatchActions } from '@/features/files/components/FileBatchActions'
import FileBreadcrumb from '@/features/files/components/FileBreadcrumb'
import FileSearchBox from '@/features/files/components/FileSearchBox'
import { DirectoryDownloadDialog } from '@/features/files/components/dialogs/DirectoryDownloadDialog'

const ServerFiles: React.FC = () => {
  const { id } = useParams<{ id: string }>()
  return id ? <FileBrowser key={id} id={id} /> : null
}

function FileBrowser({ id }: { id: string }) {
  const editor = useFileEditor(id)
  const {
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
    handleUpload,
    setIsCreateDialogOpen,
    handleBatchDeleted,
    directoryDownloadRequest,
    setDirectoryDownloadRequest,
    directoryDownloadReason,
    handleCompressServer,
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
    handleCompress,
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
  } = useFileBrowser(id)
  const { inputSearchTerm, useRegex, handleSearchChange, handleRegexChange, handleSearchClear, handleSearch, getPathHref } = navigation
  const compressionFile = compression === 'server' ? null : compression

  if (filesError && !fileData) {
    return <Alert variant="destructive"><AlertTitle>加载文件列表失败</AlertTitle><AlertDescription>{filesError.message}<Button variant="outline" onClick={handleRefresh} disabled={isFetchingFiles}>重试</Button></AlertDescription></Alert>
  }

  return (
    <FileSnapshotRecovery serverId={id}><div className="space-y-4">
      <DragDropOverlay
        isDragging={isDragging}
        isScanning={isScanning}
        allowDirectories={true}
        pageType="serverFiles"
      />

      <PageHeader
        title="文件"
        icon={<Folder className="h-5 w-5" />}
        serverTag={hasServerInfo ? serverInfo?.name : undefined}
        actions={
          <FileToolbar
            currentPath={currentPath}
            parentHref={getPathHref(parentPath)}
            serverId={id}
            isLoadingFiles={isFetchingFiles}
            createArchiveMutation={createArchiveMutation}
            populateServerMutation={populateServerMutation}
            restoreOwnershipMutation={{
              isPending:
                restoreOwnershipMutation.isPending ||
                ownershipTask?.status === 'pending' ||
                ownershipTask?.status === 'running',
            }}
            onNavigateToParent={handleNavigateToParent}
            onRefresh={handleRefresh}
            onUpload={handleUpload}
            onCreateFile={() => setIsCreateDialogOpen(true)}
            onCompressServer={handleCompressServer}
            onReplaceServerFiles={handleReplaceServerFiles}
            onRestoreOwnership={handleRestoreOwnership}
          />
        }
      />

      <Card>
        <CardContent className="flex flex-col gap-4">
          <div className="flex items-center justify-between gap-4">
            <FileBreadcrumb
              currentPath={currentPath}
              getPathHref={getPathHref}
              onNavigateToPath={handleNavigateToPath}
            />
            <div className="flex items-center gap-2">
              <div className="shrink-0 min-w-75 max-w-md">
                <FileSearchBox
                  ref={searchBoxRef}
                  searchTerm={inputSearchTerm}
                  useRegex={useRegex}
                  onSearchChange={handleSearchChange}
                  onRegexChange={handleRegexChange}
                  onClear={handleSearchClear}
                  onSearch={handleSearch}
                  placeholder="按回车键搜索当前文件夹..."
                />
              </div>
              <Button
                variant="outline"
                onClick={() => setIsDeepSearchDialogOpen(true)}
              >
                <Search className="mr-2 h-4 w-4" />
                高级搜索
              </Button>
            </div>
          </div>

          <FileTable
            getPathHref={getPathHref}
            fileData={filteredFileData}
            isLoadingFiles={isLoadingFiles}
            selectedFiles={selectedFiles}
            setSelectedFiles={setSelectedFiles}
            currentPage={currentPage}
            pageSize={pageSize}
            setCurrentPage={setCurrentPage}
            setPageSize={setPageSize}
            serverId={id}
            onFileEdit={editor.handleFileEdit}
            onFileDelete={handleFileDelete}
            onFileDownload={handleFileDownload}
            directoryDownloadReason={directoryDownloadReason}
            onFileRename={setRenamingFile}
            onFolderOpen={handleFolderOpen}
            onFileCompress={handleCompress}
            createArchiveMutation={createArchiveMutation}
          />
          <div className={selectedFiles.length ? '' : 'hidden'} aria-hidden={!selectedFiles.length} inert={!selectedFiles.length}>
            <FileBatchActions
              key={JSON.stringify([id, currentPath])}
              serverId={id}
              paths={selectedFiles}
              basePath={currentPath}
              onDeleted={handleBatchDeleted}
            />
          </div>
        </CardContent>
      </Card>

      <CreateDialog
        open={isCreateDialogOpen}
        onCancel={() => setIsCreateDialogOpen(false)}
        onSubmit={handleCreateFile}
        confirmLoading={createFileMutation.isPending}
      />

      <RenameDialog
        open={!!renamingFile}
        onCancel={() => setRenamingFile(null)}
        onSubmit={handleRenameSubmit}
        initialName={renamingFile?.name}
        confirmLoading={renameFileMutation.isPending}
      />

      <FileEditDialog
        open={editor.isEditDialogOpen}
        onCancel={editor.closeEditor}
        onSave={editor.handleFileSave}
        onShowDiff={editor.handleShowDiff}
        editingFile={editor.editingFile}
        fileContent={editor.fileContent}
        setFileContent={editor.setFileContent}
        originalFileContent={editor.originalFileContent}
        isLoadingContent={editor.isLoadingContent}
        contentReady={editor.editorDraft.ready}
        contentError={editor.contentError?.message}
        onRetry={() => { void editor.refetchContent() }}
        confirmLoading={editor.updateFileMutation.isPending}
        serverId={id}
        getCurrentFileLanguageConfig={editor.getCurrentFileLanguageConfig}
      />

      <FileDiffDialog
        open={editor.isDiffDialogOpen}
        onCancel={() => editor.setIsDiffDialogOpen(false)}
        originalFileContent={editor.originalFileContent}
        fileContent={editor.fileContent}
        serverId={id}
        getCurrentFileLanguageConfig={editor.getCurrentFileLanguageConfig}
      />

      <Alert>
        <AlertTitle>文件管理说明</AlertTitle>
        <AlertDescription>
          您可以浏览、编辑和管理服务器文件。点击文件夹名称或文件夹图标可以进入目录。配置文件可以直接编辑，其他文件可以下载查看。上传的文件将保存到当前目录中。
        </AlertDescription>
      </Alert>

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

      <CompressionConfirmDialog
        open={!!compression}
        onCancel={closeCompression}
        onOk={handleCompressionConfirm}
        confirmLoading={createArchiveMutation.isPending || (!!compressionTaskId && !compressionTask)}
        task={compressionTask}
        selectedFile={compressionFile}
        currentPath={currentPath}
        compressionType={compression === 'server' ? 'server' : compressionFile?.type === 'directory' ? 'folder' : 'file'}
        serverName={hasServerInfo ? serverInfo?.name : ''}
      />

      <CompressionResultDialog
        open={!!compressionResult}
        onCancel={() => setCompressionResult(null)}
        archiveFilename={compressionResult?.filename || ''}
        message={compressionResult?.message || ''}
        onDownload={handleDownloadCompressed}
        downloadLoading={false}
      />

      <FileDeepSearchDialog
        key={JSON.stringify([id, currentPath])}
        open={isDeepSearchDialogOpen}
        onCancel={() => setIsDeepSearchDialogOpen(false)}
        serverId={id}
        currentPath={currentPath}
        onNavigate={handleDeepSearchNavigate}
      />

      <DirectoryDownloadDialog
        key={JSON.stringify(directoryDownloadRequest)}
        serverId={id}
        request={directoryDownloadRequest}
        onClose={() => setDirectoryDownloadRequest(null)}
      />

      {confirmDialog}
    </div></FileSnapshotRecovery>
  )
}

export default ServerFiles
